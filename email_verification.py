"""
Vérification d'email, bienvenue, relance rétention, réinitialisation de
mot de passe. Envoi via EmailJS (API HTTPS, jamais bloquée par Render).

Variables d'environnement requises sur Render :
  EMAILJS_SERVICE_ID, EMAILJS_TEMPLATE_ID, EMAILJS_PUBLIC_KEY, EMAILJS_PRIVATE_KEY
  EMAILJS_REPLY_TO est optionnelle (par défaut : contact RGPD du site).

Style éditorial : direct, professionnel, jamais criard. Un emoji maximum dans le
titre, aucun dans le corps du texte. Phrases courtes. Léger sentiment
d'urgence sur les relances, sans culpabiliser lourdement (style Duolingo,
en plus sobre).

Sécurité :
  - Code à 6 chiffres, expire après 15 minutes.
  - 5 tentatives max par code — au-delà le code est invalidé.
  - Anti-spam : pas plus d'un code toutes les 60 secondes par email.
  - Mot de passe haché AVANT stockage temporaire dans CodeVerification.
"""

import os
import random
import re
import string
import uuid
from html import escape
from datetime import datetime, timezone, timedelta

DUREE_VALIDITE_MINUTES = 15
MAX_TENTATIVES = 5
DELAI_RENVOI_SECONDES = 60
BASE_URL = os.environ.get("SITE_URL", "https://hirondelleconjugaison.onrender.com").rstrip("/")

EMAILJS_SERVICE_ID = os.environ.get("EMAILJS_SERVICE_ID")
EMAILJS_TEMPLATE_ID = os.environ.get("EMAILJS_TEMPLATE_ID")
EMAILJS_PUBLIC_KEY = os.environ.get("EMAILJS_PUBLIC_KEY")
EMAILJS_PRIVATE_KEY = os.environ.get("EMAILJS_PRIVATE_KEY")
EMAILJS_REPLY_TO = os.environ.get(
    "EMAILJS_REPLY_TO",
    os.environ.get("CONTACT_EMAIL", "hirondelleconjugaison@outlook.fr"),
)

RAPPEL_SPAM = "Si vous ne trouvez pas le message, vérifiez votre dossier de courriers indésirables."

EMAIL_VARIANTS = (
    "generic",
    "signup_code",
    "reset_code",
    "welcome",
    "streak",
    "level",
    "badge",
    "security",
)


# ──────────────────────────────────────────────────────────────
# ENVOI D'EMAIL VIA L'API EMAILJS
# ──────────────────────────────────────────────────────────────

def generer_code():
    return "".join(random.choices(string.digits, k=6))


def nouvel_id_diagnostic():
    return uuid.uuid4().hex[:12]


def _log_email_diagnostic(trace_id, event, **details):
    fields = " ".join(
        f"{key}={str(value).replace(chr(10), ' ').replace(chr(13), ' ')[:240]}"
        for key, value in details.items()
        if value is not None
    )
    print(f"[EMAIL_DIAG] id={trace_id} event={event} {fields}".rstrip(), flush=True)


def _safe_email_error(value):
    """Masque les adresses et retire les retours à la ligne des erreurs fournisseur."""
    value = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[adresse masquée]", str(value))
    return " ".join(value.split())[:240]


def formater_message_html(message, code=None, code_label="", code_hint=""):
    """Construit le corps HTML en échappant le texte et en mettant le code en évidence."""
    paragraphes = [
        paragraphe for paragraphe in message.strip().split("\n\n") if paragraphe.strip()
    ]
    html_paragraphes = []
    for paragraphe in paragraphes:
        if code and paragraphe.strip() == str(code):
            html_paragraphes.append(
                '<p style="margin:0 0 20px;padding:18px 8px 16px;'
                'border:1px solid #cfe0fa;border-radius:14px;background:#f5f9ff;'
                'text-align:center;">'
                '<span style="color:#52647e;font-size:10px;font-weight:800;'
                'letter-spacing:1.1px;text-transform:uppercase;">'
                f'{escape(code_label or "Code de vérification", quote=True)}</span><br>'
                '<strong style="display:inline-block;padding:9px 0 5px;'
                'color:#1769e0;font-family:Arial,Helvetica,sans-serif;'
                'font-size:32px;letter-spacing:6px;">'
                f'{escape(str(code), quote=True)}</strong><br>'
                '<span style="color:#52647e;font-size:11px;line-height:1.5;">'
                f'{escape(code_hint or "Valable 15 minutes · à usage unique", quote=True)}'
                "</span></p>"
            )
        else:
            html_paragraphes.append(
                '<p style="margin:0 0 16px;">'
                + "<br>\n".join(
                    escape(ligne, quote=True) for ligne in paragraphe.splitlines()
                )
                + "</p>"
            )
    return "".join(html_paragraphes)


def envoyer_email(
    destinataire,
    titre,
    message,
    code=None,
    cta_url="",
    cta_label="",
    preheader="Un message de Hirondelle Conjugaison.",
    code_hint="",
    unsubscribe_url="",
    trace_id=None,
    variant="generic",
    code_label="",
    streak_days="",
    level="",
    badge_name="",
):
    """
    Retourne (succes: bool, erreur: str|None).
    Les blocs code, bouton et désabonnement sont facultatifs dans le modèle.
    """
    trace_id = trace_id or nouvel_id_diagnostic()
    _log_email_diagnostic(trace_id, "send_started")

    if variant not in EMAIL_VARIANTS:
        _log_email_diagnostic(trace_id, "send_rejected", reason="unknown_email_variant")
        return False, "Le type de courriel demandé n'est pas reconnu."

    if bool(cta_url) != bool(cta_label):
        _log_email_diagnostic(trace_id, "send_rejected", reason="incomplete_button_configuration")
        return False, "Le lien et le libellé du bouton doivent être renseignés ensemble."

    missing = [
        name for name, value in (
            ("EMAILJS_SERVICE_ID", EMAILJS_SERVICE_ID),
            ("EMAILJS_TEMPLATE_ID", EMAILJS_TEMPLATE_ID),
            ("EMAILJS_PUBLIC_KEY", EMAILJS_PUBLIC_KEY),
            ("EMAILJS_PRIVATE_KEY", EMAILJS_PRIVATE_KEY),
        )
        if not value
    ]
    _log_email_diagnostic(
        trace_id,
        "configuration_checked",
        configured=not missing,
        missing=",".join(missing) if missing else None,
    )
    if missing:
        message_erreur = "Configuration EmailJS manquante : " + ", ".join(missing)
        print(f"[ERREUR EMAIL] {message_erreur}", flush=True)
        return False, message_erreur

    try:
        import requests
        _log_email_diagnostic(trace_id, "request_started", timeout_seconds=10)
        resp = requests.post(
            "https://api.emailjs.com/api/v1.0/email/send",
            headers={"Content-Type": "application/json"},
            json={
                "service_id": EMAILJS_SERVICE_ID,
                "template_id": EMAILJS_TEMPLATE_ID,
                "user_id": EMAILJS_PUBLIC_KEY,
                "accessToken": EMAILJS_PRIVATE_KEY,
                "template_params": {
                    "to_email": destinataire,
                    "reply_to": EMAILJS_REPLY_TO,
                    "titre": titre,
                    "preheader": preheader,
                    "message": message,
                    "message_html": formater_message_html(
                        message, code=code, code_label=code_label, code_hint=code_hint
                    ),
                    "code": code or "",
                    "code_label": code_label,
                    "code_hint": code_hint,
                    "cta_url": cta_url,
                    "cta_label": cta_label,
                    "unsubscribe_url": unsubscribe_url,
                    "is_generic": variant == "generic",
                    "is_signup_code": variant == "signup_code",
                    "is_reset_code": variant == "reset_code",
                    "is_welcome": variant == "welcome",
                    "is_streak": variant == "streak",
                    "is_level": variant == "level",
                    "is_badge": variant == "badge",
                    "is_security": variant == "security",
                    "streak_days": streak_days,
                    "level": level,
                    "badge_name": badge_name,
                },
            },
            timeout=10,
        )
        _log_email_diagnostic(
            trace_id,
            "response_received",
            status=resp.status_code,
            provider_message=_safe_email_error(resp.text) if resp.status_code != 200 else None,
        )
        if resp.status_code == 200:
            _log_email_diagnostic(trace_id, "send_succeeded")
            return True, None
        return False, f"EmailJS {resp.status_code}: {_safe_email_error(resp.text)}"
    except Exception as e:
        safe_error = _safe_email_error(e)
        _log_email_diagnostic(
            trace_id,
            "request_failed",
            error_type=type(e).__name__,
            error=safe_error,
        )
        return False, f"{type(e).__name__}: {safe_error}"


# ──────────────────────────────────────────────────────────────
# 1. VÉRIFICATION D'INSCRIPTION
# ──────────────────────────────────────────────────────────────

def creer_code_inscription(db, email, nom, password_hash, trace_id=None):
    from models import CodeVerification

    trace_id = trace_id or nouvel_id_diagnostic()
    _log_email_diagnostic(trace_id, "signup_verification_started")
    recent = (
        CodeVerification.query
        .filter_by(email=email, type="inscription", utilise=False)
        .order_by(CodeVerification.date_creation.desc())
        .first()
    )
    if recent:
        age = (datetime.now(timezone.utc) - recent.date_creation.replace(tzinfo=timezone.utc)).total_seconds()
        if age < DELAI_RENVOI_SECONDES:
            _log_email_diagnostic(
                trace_id,
                "signup_verification_throttled",
                age_seconds=int(age),
            )
            return False, f"Code déjà envoyé il y a moins d'une minute. {RAPPEL_SPAM}"

    CodeVerification.query.filter_by(email=email, type="inscription", utilise=False).update({"utilise": True})
    _log_email_diagnostic(trace_id, "previous_codes_invalidated")

    code = generer_code()
    entry = CodeVerification(
        email=email, code=code, type="inscription",
        nom_en_attente=nom, password_hash_en_attente=password_hash,
        expire_le=datetime.now(timezone.utc) + timedelta(minutes=DUREE_VALIDITE_MINUTES),
    )
    db.session.add(entry)
    db.session.commit()
    _log_email_diagnostic(trace_id, "verification_code_stored", expires_in_minutes=DUREE_VALIDITE_MINUTES)

    prenom = f" {nom}" if nom else ""
    message = (
        f"Bonjour{prenom},\n\n"
        "Veuillez saisir le code ci-dessous pour confirmer votre adresse e-mail. "
        "Ne le communiquez à personne.\n\n"
        f"{code}\n\n"
        f"Ce code expire dans {DUREE_VALIDITE_MINUTES} minutes.\n\n"
        "Si vous n'êtes pas à l'origine de ce mail, veuillez l'ignorer."
    )
    succes, erreur = envoyer_email(
        email,
        "Confirmez votre adresse e-mail",
        message,
        code=code,
        code_label="Code de confirmation",
        code_hint=f"Valable {DUREE_VALIDITE_MINUTES} minutes · utilisable une seule fois",
        preheader="Saisissez le code pour confirmer votre adresse e-mail.",
        trace_id=trace_id,
        variant="signup_code",
    )
    if not succes:
        _log_email_diagnostic(trace_id, "signup_verification_email_failed", error=erreur)
        return False, "L'envoi de l'email a échoué. Réessaie dans quelques instants."

    _log_email_diagnostic(trace_id, "signup_verification_email_succeeded")
    return True, f"Un code a été envoyé à votre adresse e-mail. {RAPPEL_SPAM}"


def valider_code_inscription(db, email, code_saisi):
    from models import CodeVerification, User

    entry = (
        CodeVerification.query
        .filter_by(email=email, type="inscription", utilise=False)
        .order_by(CodeVerification.date_creation.desc())
        .first()
    )
    if not entry:
        return False, "Aucun code en attente pour cet email. Recommence l'inscription.", None
    if datetime.now(timezone.utc) > entry.expire_le.replace(tzinfo=timezone.utc):
        return False, "Ce code a expiré. Demande-en un nouveau.", None
    if entry.tentatives >= MAX_TENTATIVES:
        return False, "Trop de tentatives incorrectes. Demande un nouveau code.", None
    if entry.code != code_saisi.strip():
        entry.tentatives += 1
        db.session.commit()
        restantes = MAX_TENTATIVES - entry.tentatives
        return False, f"Code incorrect. {restantes} tentative(s) restante(s).", None

    if User.query.filter_by(email=email).first():
        entry.utilise = True
        db.session.commit()
        return False, "Un compte existe déjà avec cet email.", None

    user = User(
        email=email, nom=entry.nom_en_attente, password_hash=entry.password_hash_en_attente,
        methode_connexion="email", email_verifie=True,
    )
    entry.utilise = True
    db.session.add(user)
    db.session.commit()
    return True, "Compte créé et vérifié.", user


# ──────────────────────────────────────────────────────────────
# 2. EMAIL DE BIENVENUE — une seule fois, juste après création du compte
# ──────────────────────────────────────────────────────────────

def envoyer_email_bienvenue(user):
    """À appeler une fois, juste après la création réussie d'un compte
    (email vérifié OU première connexion OAuth)."""
    prenom = user.nom or ""
    salutation = f"Bonjour {prenom}," if prenom else "Bonjour,"

    message = (
        f"{salutation}\n\n"
        "Votre compte est prêt. Vous pouvez commencer un exercice et retrouver "
        "votre progression à tout moment."
    )
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre="Bienvenue, votre espace est prêt",
        message=message,
        cta_url=f"{BASE_URL}/quiz?mode=entrainement",
        cta_label="Commencer un exercice",
        preheader="Votre compte est prêt. Commencez un premier exercice.",
        variant="welcome",
    )
    return succes


# ──────────────────────────────────────────────────────────────
# 3. RÉINITIALISATION DE MOT DE PASSE
# ──────────────────────────────────────────────────────────────

def creer_code_reset_password(db, email):
    from models import CodeVerification, User

    MSG_NEUTRE = f"Si un compte existe avec cette adresse, un code vient d'être envoyé. {RAPPEL_SPAM}"

    user = User.query.filter_by(email=email).first()
    if not user or user.methode_connexion != "email":
        return True, MSG_NEUTRE

    recent = (
        CodeVerification.query
        .filter_by(email=email, type="reset_password", utilise=False)
        .order_by(CodeVerification.date_creation.desc())
        .first()
    )
    if recent:
        age = (datetime.now(timezone.utc) - recent.date_creation.replace(tzinfo=timezone.utc)).total_seconds()
        if age < DELAI_RENVOI_SECONDES:
            return True, MSG_NEUTRE

    CodeVerification.query.filter_by(email=email, type="reset_password", utilise=False).update({"utilise": True})

    code = generer_code()
    entry = CodeVerification(
        email=email, code=code, type="reset_password",
        expire_le=datetime.now(timezone.utc) + timedelta(minutes=DUREE_VALIDITE_MINUTES),
    )
    db.session.add(entry)
    db.session.commit()

    message = (
        "Bonjour,\n\n"
        "Veuillez saisir le code ci-dessous pour réinitialiser votre mot de passe.\n\n"
        f"{code}\n\n"
        f"Ce code expire dans {DUREE_VALIDITE_MINUTES} minutes.\n\n"
        "Si vous n'êtes pas à l'origine de ce mail, veuillez l'ignorer."
    )
    envoye, erreur = envoyer_email(
        email,
        "Votre code de réinitialisation",
        message,
        code=code,
        code_label="Code de réinitialisation",
        code_hint=f"Valable {DUREE_VALIDITE_MINUTES} minutes · utilisable une seule fois",
        preheader="Saisissez le code pour choisir un nouveau mot de passe.",
        variant="reset_code",
    )
    if not envoye:
        print(f"[ATTENTION] Échec envoi email de réinitialisation à {email} : {erreur}", flush=True)
    return True, MSG_NEUTRE


def envoyer_email_mot_de_passe_modifie(user):
    """Confirme le changement réussi du mot de passe, sans révéler de secret."""
    succes, erreur = envoyer_email(
        user.email,
        "Votre mot de passe a été modifié",
        (
            "Le mot de passe de votre compte vient d'être modifié. "
            "Si vous n'êtes pas à l'origine de cette modification, contactez-nous à "
            f"{EMAILJS_REPLY_TO}."
        ),
        preheader="Confirmation de sécurité pour votre compte Hirondelle.",
        variant="security",
    )
    if not succes:
        print(f"[ATTENTION] Échec de l'avis de changement de mot de passe : {erreur}", flush=True)
    return succes


def envoyer_email_compte_supprime(email):
    """Confirme la suppression du compte après la suppression effective en base."""
    succes, erreur = envoyer_email(
        email,
        "Votre compte a été supprimé",
        (
            "Votre compte et les données associées ont été supprimés. "
            "Si vous n'êtes pas à l'origine de cette demande, contactez-nous à "
            f"{EMAILJS_REPLY_TO}."
        ),
        preheader="Confirmation de la suppression de votre compte.",
        variant="security",
    )
    if not succes:
        print(f"[ATTENTION] Échec de l'avis de suppression de compte : {erreur}", flush=True)
    return succes


def valider_code_et_changer_password(db, bcrypt, email, code_saisi, nouveau_password):
    from models import CodeVerification, User

    entry = (
        CodeVerification.query
        .filter_by(email=email, type="reset_password", utilise=False)
        .order_by(CodeVerification.date_creation.desc())
        .first()
    )
    if not entry:
        return False, "Aucune demande de réinitialisation en attente pour cet email."
    if datetime.now(timezone.utc) > entry.expire_le.replace(tzinfo=timezone.utc):
        return False, "Ce code a expiré. Recommence la procédure."
    if entry.tentatives >= MAX_TENTATIVES:
        return False, "Trop de tentatives. Recommence la procédure."
    if entry.code != code_saisi.strip():
        entry.tentatives += 1
        db.session.commit()
        restantes = MAX_TENTATIVES - entry.tentatives
        return False, f"Code incorrect. {restantes} tentative(s) restante(s)."

    user = User.query.filter_by(email=email).first()
    if not user:
        return False, "Compte introuvable."

    user.password_hash = bcrypt.generate_password_hash(nouveau_password).decode("utf-8")
    entry.utilise = True
    db.session.commit()
    return True, "Mot de passe mis à jour. Vous pouvez vous connecter."


# ──────────────────────────────────────────────────────────────
# 4. RELANCES DE RÉTENTION — 3 variantes selon la situation
# ──────────────────────────────────────────────────────────────

def envoyer_email_relance(user, base_url=BASE_URL):
    """
    Appelé pour les utilisateurs inactifs depuis exactement 3 jours.
    Trois messages différents selon le profil :
      - streak actif > 3 jours : urgence sur la perte du streak
      - streak actif court (1-3) : encouragement, pas encore assez investi pour l'urgence
      - pas de streak : relance neutre, invite simplement à reprendre
    """
    if not user.email_verifie:
        return False

    if user.streak_jours >= 4:
        titre = "Votre série peut reprendre"
        message = (
            "Votre série s'est interrompue, mais vos progrès restent acquis. "
            "Une courte séance vous permettra de reprendre."
        )
    elif user.streak_jours >= 1:
        titre = "Reprenez quand vous le souhaitez"
        message = (
            "Inutile de rattraper les jours passés. "
            "Une courte session vous permettra de reprendre à votre rythme."
        )
    else:
        titre = "Envie de reprendre la conjugaison ?"
        message = (
            "Cela fait quelques jours que vous n'avez pas pratiqué. "
            "Choisissez un verbe et répondez à quelques questions, à votre rythme."
        )

    from rappels import token_desabonnement
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre=titre,
        message=message,
        cta_url=f"{base_url}/quiz?mode=entrainement", cta_label="Reprendre un exercice",
        preheader="Reprenez la conjugaison quand vous le souhaitez.",
        unsubscribe_url=f"{base_url}/desabonnement/{token_desabonnement(user.id)}",
        variant="streak",
        streak_days=user.streak_jours,
    )
    return succes


# ──────────────────────────────────────────────────────────────
# 5. NOUVEAU NIVEAU ATTEINT
# ──────────────────────────────────────────────────────────────

def envoyer_email_niveau(user, base_url=BASE_URL):
    """
    À déclencher quand un utilisateur passe un niveau (level_up=True dans
    la logique de gamification). Optionnel : peut être limité aux paliers
    marquants (5, 10, 20...) pour ne pas sursolliciter côté quota email.
    """
    message = (
        "Chaque réponse vous a permis de progresser. Continuez à votre rythme, "
        "un verbe après l'autre."
    )
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre=f"Niveau {user.niveau} atteint !",
        message=message,
        cta_url=f"{base_url}/compte",
        cta_label="Voir votre progression",
        preheader=f"Vous venez d'atteindre le niveau {user.niveau}.",
        variant="level",
        level=user.niveau,
    )
    return succes


# ──────────────────────────────────────────────────────────────
# 6. NOUVEAU BADGE DÉBLOQUÉ
# ──────────────────────────────────────────────────────────────

def envoyer_email_badge(user, badge_nom, badge_description, base_url=BASE_URL):
    """
    À déclencher à chaque badge nouvellement débloqué. Le texte reste
    factuel plutôt qu'exalté — le badge parle de lui-même.
    """
    message = badge_description or "Un nouveau jalon dans votre progression."
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre=f"Badge débloqué : {badge_nom}",
        message=message,
        cta_url=f"{base_url}/badges",
        cta_label="Voir vos badges",
        preheader=f"Vous avez obtenu un nouveau badge : {badge_nom}.",
        variant="badge",
        badge_name=badge_nom,
    )
    return succes
