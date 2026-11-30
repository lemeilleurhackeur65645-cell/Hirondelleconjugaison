"""
Vérification d'email, bienvenue, relance rétention, réinitialisation de
mot de passe. Envoi via EmailJS (API HTTPS, jamais bloquée par Render).

Variables d'environnement requises sur Render :
  EMAILJS_SERVICE_ID, EMAILJS_TEMPLATE_ID, EMAILJS_PUBLIC_KEY, EMAILJS_PRIVATE_KEY
  EMAILJS_REPLY_TO est optionnelle (par défaut : contact RGPD du site).

Ton éditorial : direct, personnel, jamais criard. Un emoji maximum dans le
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
import string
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

RAPPEL_SPAM = "Pas dans ta boîte de réception ? Regarde du côté des spams."


# ──────────────────────────────────────────────────────────────
# ENVOI D'EMAIL VIA L'API EMAILJS
# ──────────────────────────────────────────────────────────────

def generer_code():
    return "".join(random.choices(string.digits, k=6))


def formater_message_html(message):
    """Construit des paragraphes HTML à partir du texte en échappant son contenu."""
    paragraphes = [
        paragraphe for paragraphe in message.strip().split("\n\n") if paragraphe.strip()
    ]
    return "".join(
        "<p>" + "<br>\n".join(escape(ligne, quote=True) for ligne in paragraphe.splitlines()) + "</p>"
        for paragraphe in paragraphes
    )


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
    categorie="UN MOT DE L'ÉQUIPE",
):
    """
    Retourne (succes: bool, erreur: str|None).
    Les blocs code, bouton et désabonnement sont facultatifs dans le modèle.
    """
    if bool(cta_url) != bool(cta_label):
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
    if missing:
        message_erreur = "Configuration EmailJS manquante : " + ", ".join(missing)
        print(f"[ERREUR EMAIL] {message_erreur}", flush=True)
        return False, message_erreur

    import requests
    try:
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
                    "categorie": categorie,
                    "preheader": preheader,
                    "message": message,
                    "message_html": formater_message_html(message),
                    "code": code or "",
                    "code_hint": code_hint,
                    "cta_url": cta_url,
                    "cta_label": cta_label,
                    "unsubscribe_url": unsubscribe_url,
                },
            },
            timeout=10,
        )
        if resp.status_code == 200:
            return True, None
        return False, f"EmailJS {resp.status_code}: {resp.text[:200]}"
    except Exception as e:
        return False, str(e)


# ──────────────────────────────────────────────────────────────
# 1. VÉRIFICATION D'INSCRIPTION
# ──────────────────────────────────────────────────────────────

def creer_code_inscription(db, email, nom, password_hash):
    from models import CodeVerification

    recent = (
        CodeVerification.query
        .filter_by(email=email, type="inscription", utilise=False)
        .order_by(CodeVerification.date_creation.desc())
        .first()
    )
    if recent:
        age = (datetime.now(timezone.utc) - recent.date_creation.replace(tzinfo=timezone.utc)).total_seconds()
        if age < DELAI_RENVOI_SECONDES:
            return False, f"Code déjà envoyé il y a moins d'une minute. {RAPPEL_SPAM}"

    CodeVerification.query.filter_by(email=email, type="inscription", utilise=False).update({"utilise": True})

    code = generer_code()
    entry = CodeVerification(
        email=email, code=code, type="inscription",
        nom_en_attente=nom, password_hash_en_attente=password_hash,
        expire_le=datetime.now(timezone.utc) + timedelta(minutes=DUREE_VALIDITE_MINUTES),
    )
    db.session.add(entry)
    db.session.commit()

    prenom = f" {nom}" if nom else ""
    message = (
        f"Salut{prenom},\n\n"
        "tu as demandé à créer un compte Hirondelle Conjugaison. Saisis le code ci-dessous "
        "sur la page d'inscription pour confirmer que cette adresse t'appartient.\n\n"
        f"Ce code expire dans {DUREE_VALIDITE_MINUTES} minutes. Ne le partage avec personne. "
        "Si tu n'es pas à l'origine de cette demande, ignore simplement ce message."
    )
    succes, erreur = envoyer_email(
        email,
        "Confirme ton adresse email",
        message,
        code=code,
        code_hint=f"Valable {DUREE_VALIDITE_MINUTES} minutes · utilisable une seule fois",
        preheader="Encore une étape pour confirmer ton adresse et créer ton compte.",
        categorie="CONFIRMATION D'ADRESSE",
    )
    if not succes:
        print(f"[ATTENTION] Échec envoi email inscription à {email} : {erreur}", flush=True)
        return False, "L'envoi de l'email a échoué. Réessaie dans quelques instants."

    return True, f"Code envoyé à ton adresse email. {RAPPEL_SPAM}"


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
    salutation = f"Salut {prenom}." if prenom else "Salut."

    message = (
        f"{salutation}\n\n"
        "Ton compte est prêt. Tu peux commencer tout de suite, sans préparer quoi que ce soit :\n\n"
        "• Lance un quiz d'entraînement et réponds à ton rythme.\n"
        "• Travaille un verbe ou un temps précis quand tu veux cibler une difficulté.\n"
        "• Retrouve tes résultats, tes séries et tes badges dans ton espace personnel.\n\n"
        "Une courte session suffit pour reprendre plus tard exactement là où tu en es."
    )
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre="Bienvenue, ton espace est prêt",
        message=message,
        cta_url=f"{BASE_URL}/quiz?mode=entrainement",
        cta_label="Commencer un quiz",
        preheader="Découvre ton espace et lance un premier quiz quand tu veux.",
        categorie="TON ESPACE EST PRÊT",
    )
    return succes


# ──────────────────────────────────────────────────────────────
# 3. RÉINITIALISATION DE MOT DE PASSE
# ──────────────────────────────────────────────────────────────

def creer_code_reset_password(db, email):
    from models import CodeVerification, User

    MSG_NEUTRE = f"Si un compte existe avec cet email, un code vient d'être envoyé. {RAPPEL_SPAM}"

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
        "Une demande de réinitialisation du mot de passe a été faite pour ton compte. "
        "Utilise le code ci-dessous sur la page de réinitialisation. "
        f"Il expire dans {DUREE_VALIDITE_MINUTES} minutes et ne peut servir qu'une fois.\n\n"
        "Si tu n'as pas demandé ce changement, ignore cet email : ton mot de passe ne changera pas."
    )
    envoye, erreur = envoyer_email(
        email,
        "Ton code de réinitialisation",
        message,
        code=code,
        code_hint=f"Valable {DUREE_VALIDITE_MINUTES} minutes · utilisable une seule fois",
        preheader="Voici le code demandé pour choisir un nouveau mot de passe.",
        categorie="SÉCURITÉ DU COMPTE",
    )
    if not envoye:
        print(f"[ATTENTION] Échec envoi email de réinitialisation à {email} : {erreur}", flush=True)
    return True, MSG_NEUTRE


def envoyer_email_mot_de_passe_modifie(user):
    """Confirme le changement réussi du mot de passe, sans révéler de secret."""
    succes, erreur = envoyer_email(
        user.email,
        "Ton mot de passe a été modifié",
        (
            "Le mot de passe de ton compte vient d'être modifié.\n\n"
            "Si tu es à l'origine de cette action, tu n'as rien d'autre à faire. "
            "Si ce n'est pas toi, écris-nous dès que possible à "
            f"{EMAILJS_REPLY_TO}."
        ),
        preheader="Confirmation de sécurité pour ton compte Hirondelle.",
        categorie="SÉCURITÉ DU COMPTE",
    )
    if not succes:
        print(f"[ATTENTION] Échec de l'avis de changement de mot de passe : {erreur}", flush=True)
    return succes


def envoyer_email_compte_supprime(email):
    """Confirme la suppression du compte après la suppression effective en base."""
    succes, erreur = envoyer_email(
        email,
        "Ton compte a été supprimé",
        (
            "La suppression de ton compte Hirondelle Conjugaison est terminée. "
            "Les données associées au compte ont été supprimées de nos tables actives.\n\n"
            "Si tu n'es pas à l'origine de cette demande, contacte-nous à "
            f"{EMAILJS_REPLY_TO}."
        ),
        preheader="Confirmation de la suppression de ton compte.",
        categorie="CONFIRMATION DE SUPPRESSION",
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
    return True, "Mot de passe mis à jour. Tu peux te connecter."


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
        titre = "Ta série peut encore repartir"
        message = (
            f"Tu avais construit une série de {user.streak_jours} jours. "
            "Elle s'est interrompue, mais tes progrès, eux, sont toujours là. "
            "Une courte session suffit pour reprendre tranquillement."
        )
    elif user.streak_jours >= 1:
        titre = "On reprend quand tu veux"
        message = (
            f"Tu avais commencé une série de {user.streak_jours} jour(s). "
            "Pas besoin de rattraper quoi que ce soit : reprends simplement à ton rythme."
        )
    else:
        titre = "Une petite pause conjugaison ?"
        message = (
            "Cela fait quelques jours que tu n'as pas pratiqué. "
            "Choisis un verbe, réponds à quelques questions et retrouve ton rythme, "
            "sans pression."
        )

    from rappels import token_desabonnement
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre=titre,
        message=message,
        cta_url=f"{base_url}/quiz?mode=entrainement", cta_label="Reprendre l'entraînement",
        preheader="Un petit rappel pour reprendre la conjugaison à ton rythme.",
        unsubscribe_url=f"{base_url}/desabonnement/{token_desabonnement(user.id)}",
        categorie="À TON RYTHME",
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
        f"Bravo! Tu viens de passer niveau {user.niveau}. Ça se joue à l'XP accumulée "
        "question après question — continue sur cette voie, pour passer au niveau supérieur."
    )
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre=f"Niveau {user.niveau} atteint !",
        message=message,
        cta_url=f"{base_url}/compte",
        cta_label="Voir ma progression",
        preheader=f"Tu viens de passer au niveau {user.niveau}.",
        categorie="NOUVEAU NIVEAU",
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
    message = f"Tu viens de débloquer le badge « {badge_nom} », bravo! {badge_description}"
    succes, _ = envoyer_email(
        destinataire=user.email,
        titre=f"Badge débloqué : {badge_nom}",
        message=message,
        cta_url=f"{base_url}/badges",
        cta_label="Voir tous mes badges",
        preheader=f"Un nouveau badge t'attend : {badge_nom}.",
        categorie="NOUVEAU BADGE",
    )
    return succes
