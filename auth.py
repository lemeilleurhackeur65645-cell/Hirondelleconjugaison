"""
Authentification — Hirondelle Conjugaison.
Gère : inscription/connexion par email, et connexion OAuth Google + Github.

Variables d'environnement nécessaires sur Render :
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
  GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET
Tant qu'elles ne sont pas définies, les boutons Google/Github affichent
un message clair plutôt que de planter.
"""

import os
from flask import Blueprint, render_template, redirect, url_for, request, flash, session
from flask_login import login_user, logout_user, login_required, current_user
from flask_bcrypt import Bcrypt
from authlib.integrations.flask_client import OAuth
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from models import db, User

bcrypt = Bcrypt()
oauth = OAuth()
auth_bp = Blueprint("auth", __name__)

# Limiter dédié à ce blueprint : créé ici (pas dans main.py) pour pouvoir
# décorer les routes directement à leur définition, sans dépendre de
# l'ordre d'exécution entre fichiers. Lié à l'app Flask via init_auth().
limiter = Limiter(key_func=get_remote_address)


def init_auth(app):
    """Appelé depuis main.py pour brancher bcrypt + oauth + rate limiting sur l'app Flask."""
    bcrypt.init_app(app)
    print("[BOOT] bcrypt.init_app OK", flush=True)

    oauth.init_app(app)
    print("[BOOT] oauth.init_app OK", flush=True)

    limiter.init_app(app)
    print("[BOOT] rate limiter (auth) OK", flush=True)

    google_id = os.environ.get("GOOGLE_CLIENT_ID")
    google_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    if google_id and google_secret:
        try:
            oauth.register(
                name="google",
                client_id=google_id,
                client_secret=google_secret,
                server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
                client_kwargs={"scope": "openid email profile"},
            )
            print("[BOOT] OAuth Google enregistré", flush=True)
        except Exception as e:
            print(f"[ATTENTION] Échec enregistrement OAuth Google : {e}", flush=True)
    else:
        print("[BOOT] OAuth Google ignoré (clés absentes)", flush=True)

    github_id = os.environ.get("GITHUB_CLIENT_ID")
    github_secret = os.environ.get("GITHUB_CLIENT_SECRET")
    if github_id and github_secret:
        try:
            oauth.register(
                name="github",
                client_id=github_id,
                client_secret=github_secret,
                access_token_url="https://github.com/login/oauth/access_token",
                authorize_url="https://github.com/login/oauth/authorize",
                api_base_url="https://api.github.com/",
                client_kwargs={"scope": "user:email"},
            )
            print("[BOOT] OAuth Github enregistré", flush=True)
        except Exception as e:
            print(f"[ATTENTION] Échec enregistrement OAuth Github : {e}", flush=True)
    else:
        print("[BOOT] OAuth Github ignoré (clés absentes)", flush=True)


def _oauth_configured(provider):
    """Vérifie si un provider OAuth a été enregistré (clés API présentes)."""
    try:
        return oauth.create_client(provider) is not None
    except Exception:
        return False


def _oauth_authorize(provider):
    callback = url_for(f"auth.callback_{provider}", _external=True)
    return getattr(oauth, provider).authorize_redirect(callback)


# ============================================================
# INSCRIPTION / CONNEXION PAR EMAIL
# ============================================================

@auth_bp.route("/inscription", methods=["GET", "POST"])
@limiter.limit("5 per minute")
def inscription():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        from email_verification import (
            _log_email_diagnostic,
            nouvel_id_diagnostic,
            creer_code_inscription,
        )

        trace_id = nouvel_id_diagnostic()
        _log_email_diagnostic(trace_id, "registration_request_received")

        # Honeypot anti-bot : un humain ne peut pas voir ni remplir ce champ
        # (caché en CSS). S'il est rempli, c'est un bot — on répond comme si
        # l'inscription avait réussi (pour ne pas indiquer au bot que sa
        # requête a été détectée), mais sans rien créer ni envoyer d'email.
        if request.form.get("site_web", "").strip():
            _log_email_diagnostic(trace_id, "registration_rejected", reason="honeypot")
            flash("Un code de vérification a été envoyé à ton adresse email.")
            return redirect(url_for("auth.inscription"))

        if request.form.get("age_ok") != "1" or request.form.get("conditions_ok") != "1":
            _log_email_diagnostic(trace_id, "registration_rejected", reason="consent_missing")
            flash("Confirme les conditions d'âge et accepte les conditions d'utilisation pour créer un compte.")
            return redirect(url_for("auth.inscription"))
        _log_email_diagnostic(trace_id, "registration_consents_valid")

        email = request.form.get("email", "").strip().lower()
        nom = request.form.get("nom", "").strip()
        password = request.form.get("password", "")

        if not email or "@" not in email:
            _log_email_diagnostic(trace_id, "registration_rejected", reason="invalid_email")
            flash("Adresse email invalide.")
            return redirect(url_for("auth.inscription"))

        if len(password) < 8:
            _log_email_diagnostic(trace_id, "registration_rejected", reason="password_too_short")
            flash("Le mot de passe doit faire au moins 8 caractères.")
            return redirect(url_for("auth.inscription"))

        if User.query.filter_by(email=email).first():
            _log_email_diagnostic(trace_id, "registration_rejected", reason="account_already_exists")
            flash("Un compte existe déjà avec cet email. Connecte-toi plutôt.")
            return redirect(url_for("auth.connexion"))
        _log_email_diagnostic(trace_id, "registration_input_validated")

        # Sécurité : on ne crée PAS encore le compte. On hache le mot de passe
        # et on envoie un code de vérification — le compte n'existera en base
        # qu'une fois ce code confirmé (voir verifier_inscription ci-dessous).
        # Ça garantit que tout compte créé a un email réellement possédé par
        # son propriétaire, condition nécessaire pour que la récupération de
        # mot de passe par email ait un sens.
        hash_pw = bcrypt.generate_password_hash(password).decode("utf-8")
        _log_email_diagnostic(trace_id, "password_hashed")

        _log_email_diagnostic(trace_id, "signup_email_flow_started")
        envoye, message = creer_code_inscription(
            db, email, nom or None, hash_pw, trace_id=trace_id
        )
        if not envoye:
            _log_email_diagnostic(trace_id, "signup_email_flow_failed")
            flash(message)
            return redirect(url_for("auth.inscription"))

        session["email_en_verification"] = email
        _log_email_diagnostic(trace_id, "verification_session_saved")
        flash(message)
        return redirect(url_for("auth.verifier_inscription"))

    return render_template("inscription.html")


@auth_bp.route("/inscription/oauth/<provider>", methods=["POST"])
@limiter.limit("5 per minute")
def inscription_oauth(provider):
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if provider not in {"google", "github"}:
        return redirect(url_for("auth.inscription"))
    if request.form.get("site_web", "").strip():
        return redirect(url_for("auth.inscription"))
    if request.form.get("age_ok") != "1" or request.form.get("conditions_ok") != "1":
        flash("Confirme les conditions d'âge et accepte les conditions d'utilisation pour créer un compte.")
        return redirect(url_for("auth.inscription"))
    if not _oauth_configured(provider):
        flash(f"L'inscription avec {provider.capitalize()} n'est pas encore configurée sur ce site.")
        return redirect(url_for("auth.inscription"))

    session["oauth_signup_provider"] = provider
    return _oauth_authorize(provider)


@auth_bp.route("/verifier-inscription", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def verifier_inscription():
    email = session.get("email_en_verification")
    if not email:
        flash("Aucune inscription en attente. Recommence depuis le début.")
        return redirect(url_for("auth.inscription"))

    if request.method == "POST":
        code = request.form.get("code", "").strip()
        from email_verification import valider_code_inscription

        succes, message, user = valider_code_inscription(db, email, code)
        if succes:
            session.pop("email_en_verification", None)
            login_user(user, remember=False)
            from email_verification import envoyer_email_bienvenue
            envoyer_email_bienvenue(user)
            flash("Compte créé et vérifié — bienvenue !")
            return redirect(url_for("index"))

        flash(message)
        return redirect(url_for("auth.verifier_inscription"))

    return render_template("verifier_code.html", email=email, contexte="inscription")


@auth_bp.route("/renvoyer-code-inscription")
@limiter.limit("3 per minute")
def renvoyer_code_inscription():
    email = session.get("email_en_verification")
    if not email:
        return redirect(url_for("auth.inscription"))

    from models import CodeVerification
    dernier = (
        CodeVerification.query
        .filter_by(email=email, type="inscription")
        .order_by(CodeVerification.date_creation.desc())
        .first()
    )
    if not dernier:
        return redirect(url_for("auth.inscription"))

    from email_verification import creer_code_inscription
    envoye, message = creer_code_inscription(db, email, dernier.nom_en_attente, dernier.password_hash_en_attente)
    flash(message)
    return redirect(url_for("auth.verifier_inscription"))


@auth_bp.route("/mot-de-passe-oublie", methods=["GET", "POST"])
@limiter.limit("3 per minute")
def mot_de_passe_oublie():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        from email_verification import creer_code_reset_password

        _, message = creer_code_reset_password(db, email)
        session["email_reset"] = email
        flash(message)
        return redirect(url_for("auth.reinitialiser_password"))

    return render_template("mot_de_passe_oublie.html")


@auth_bp.route("/reinitialiser-password", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def reinitialiser_password():
    email = session.get("email_reset")
    if not email:
        return redirect(url_for("auth.mot_de_passe_oublie"))

    if request.method == "POST":
        code = request.form.get("code", "").strip()
        nouveau_password = request.form.get("password", "")

        if len(nouveau_password) < 8:
            flash("Le mot de passe doit faire au moins 8 caractères.")
            return redirect(url_for("auth.reinitialiser_password"))

        from email_verification import valider_code_et_changer_password
        succes, message = valider_code_et_changer_password(db, bcrypt, email, code, nouveau_password)
        flash(message)
        if succes:
            session.pop("email_reset", None)
            from email_verification import envoyer_email_mot_de_passe_modifie
            user = User.query.filter_by(email=email).first()
            if user:
                envoyer_email_mot_de_passe_modifie(user)
            return redirect(url_for("auth.connexion"))
        return redirect(url_for("auth.reinitialiser_password"))

    return render_template("verifier_code.html", email=email, contexte="reset_password")


@auth_bp.route("/renvoyer-code-reset", methods=["POST"])
@limiter.limit("3 per minute")
def renvoyer_code_reset():
    email = session.get("email_reset")
    if not email:
        return redirect(url_for("auth.mot_de_passe_oublie"))

    from email_verification import creer_code_reset_password

    _, message = creer_code_reset_password(db, email)
    flash(message)
    return redirect(url_for("auth.reinitialiser_password"))


@auth_bp.route("/connexion", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def connexion():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if not user or not user.password_hash:
            flash("Email ou mot de passe incorrect.")
            return redirect(url_for("auth.connexion"))

        if not bcrypt.check_password_hash(user.password_hash, password):
            flash("Email ou mot de passe incorrect.")
            return redirect(url_for("auth.connexion"))

        if not user.email_verifie:
            flash("Ce compte n'est pas encore vérifié. Vérifie ta boîte mail ou demande un nouveau code.")
            session["email_en_verification"] = email
            return redirect(url_for("auth.verifier_inscription"))

        login_user(user, remember=bool(request.form.get("rester")))
        return redirect(url_for("index"))

    return render_template("connexion.html")


@auth_bp.route("/deconnexion")
@login_required
def deconnexion():
    logout_user()
    return redirect(url_for("index"))


# ============================================================
# OAUTH GOOGLE
# ============================================================

@auth_bp.route("/connexion/google")
def connexion_google():
    session.pop("oauth_signup_provider", None)
    if not _oauth_configured("google"):
        flash("La connexion Google n'est pas encore configurée sur ce site.")
        return redirect(url_for("auth.connexion"))
    return _oauth_authorize("google")


@auth_bp.route("/callback/google")
def callback_google():
    signup_requested = session.pop("oauth_signup_provider", None) == "google"
    token = oauth.google.authorize_access_token()
    info = token.get("userinfo")
    if not info or not info.get("email"):
        flash("Connexion Google impossible — réessaie.")
        return redirect(url_for("auth.connexion"))

    email = info["email"].lower()
    user = User.query.filter_by(email=email).first()
    if not user:
        if not signup_requested:
            flash("Pour créer un compte, passe d'abord par le formulaire d'inscription et confirme les conditions.")
            return redirect(url_for("auth.inscription"))
        user = User(email=email, nom=info.get("name"), methode_connexion="google", email_verifie=True)
        db.session.add(user)
        db.session.commit()
        from email_verification import envoyer_email_bienvenue
        envoyer_email_bienvenue(user)

    login_user(user, remember=False)
    return redirect(url_for("index"))


# ============================================================
# OAUTH GITHUB
# ============================================================

@auth_bp.route("/connexion/github")
def connexion_github():
    session.pop("oauth_signup_provider", None)
    if not _oauth_configured("github"):
        flash("La connexion Github n'est pas encore configurée sur ce site.")
        return redirect(url_for("auth.connexion"))
    return _oauth_authorize("github")


@auth_bp.route("/callback/github")
def callback_github():
    signup_requested = session.pop("oauth_signup_provider", None) == "github"
    token = oauth.github.authorize_access_token()
    resp = oauth.github.get("user", token=token)
    profile = resp.json()

    email = profile.get("email")
    if not email:
        # Github ne renvoie pas toujours l'email dans /user — fallback sur /user/emails
        resp_emails = oauth.github.get("user/emails", token=token)
        emails = resp_emails.json()
        primary = next((e["email"] for e in emails if e.get("primary")), None)
        email = primary or (emails[0]["email"] if emails else None)

    if not email:
        flash("Impossible de récupérer ton email Github — réessaie ou utilise un autre mode de connexion.")
        return redirect(url_for("auth.connexion"))

    email = email.lower()
    user = User.query.filter_by(email=email).first()
    if not user:
        if not signup_requested:
            flash("Pour créer un compte, passe d'abord par le formulaire d'inscription et confirme les conditions.")
            return redirect(url_for("auth.inscription"))
        user = User(email=email, nom=profile.get("login"), methode_connexion="github", email_verifie=True)
        db.session.add(user)
        db.session.commit()
        from email_verification import envoyer_email_bienvenue
        envoyer_email_bienvenue(user)

    login_user(user, remember=False)
    return redirect(url_for("index"))

def supprimer_donnees_utilisateur(user):
    """Supprime le compte et TOUTES les données associées (sans commit)."""
    from models import AgregatVerbe, ReponseRecente, CodeVerification, Ticket
    for t in Ticket.query.filter_by(user_id=user.id).all():
        db.session.delete(t)  # le cascade supprime aussi les messages du fil
    AgregatVerbe.query.filter_by(user_id=user.id).delete()
    ReponseRecente.query.filter_by(user_id=user.id).delete()
    CodeVerification.query.filter_by(email=user.email).delete()
    db.session.delete(user)


@auth_bp.route("/supprimer-compte", methods=["POST"])
@login_required
def supprimer_compte():
    from models import User
    user = User.query.get(current_user.id)  # vrai objet, indépendant du proxy current_user
    email = user.email
    logout_user()
    supprimer_donnees_utilisateur(user)
    db.session.commit()
    from email_verification import envoyer_email_compte_supprime
    envoyer_email_compte_supprime(email)
    flash("Ton compte et toutes les données associées ont été supprimés définitivement.")
    return redirect(url_for("index"))
