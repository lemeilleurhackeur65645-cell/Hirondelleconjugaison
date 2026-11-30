# Guide complet : reconstruire EmailJS pour Hirondelle

Ce guide repart d'un **compte EmailJS neuf** relié à
`hirondelleconjugaison@outlook.fr`. L'application utilise un service Outlook et
un modèle HTML responsive partagé pour tous les emails transactionnels.

Le modèle a été volontairement simplifié : une seule colonne, le logo en
premier, un message court, le code ou le bouton seulement s'il est utile, puis
les liens légaux. Cette approche reprend les principes de sobriété des
[emails transactionnels de Tabular](https://tabular.email/blog/how-to-design-transactional-emails)
et des [exemples minimalistes de NitroSend](https://nitrosend.com/email-examples/style/minimal).

> **Important :** le code du site est prêt, mais EmailJS et Render sont des
> comptes externes. Il faut créer le service/modèle et saisir les clés dans
> Render pour que les emails partent réellement. Ne colle aucune clé privée
> dans Git, une capture, un ticket ou ce chat.

## Ce qui sera envoyé

| Événement | Objet du message |
| --- | --- |
| Inscription par email | Code de vérification, expiration, avertissement de sécurité |
| Première inscription terminée | Bienvenue personnalisée avec lien vers le premier quiz |
| Mot de passe oublié | Code à usage unique et consigne si la demande n'est pas reconnue |
| Mot de passe modifié | Avis de sécurité après changement réussi |
| Suppression du compte | Confirmation après suppression en base |
| Rappel d'activité | Invitation légère à reprendre, avec désabonnement direct |

Le niveau et les badges ne déclenchent pas de messages automatiques : on évite
ainsi d'inonder la boîte de réception. Le texte et la hiérarchie sont adaptés à
chaque événement, mais la présentation reste cohérente dans un seul modèle.

## Avant de commencer

Prépare :

- l'accès à la nouvelle adresse `hirondelleconjugaison@outlook.fr` ;
- l'accès au nouveau compte [EmailJS](https://dashboard.emailjs.com/) ;
- l'accès au service web Hirondelle dans [Render](https://dashboard.render.com/) ;
- une boîte de réception de test que tu peux consulter.

Le service Outlook personnel est conçu pour de petits volumes. Les emails
transactionnels et quelques rappels conviennent à cet usage ; n'utilise pas ce
compte pour une campagne massive ou des envois non sollicités. Les limites
exactes dépendent du fournisseur et de l'offre EmailJS.

## Étape 1 — Créer le compte EmailJS

1. Ouvre le tableau de bord EmailJS et crée le nouveau compte.
2. Vérifie l'adresse de compte selon les instructions affichées par EmailJS.
3. Dans **Account → General**, repère les clés du compte. Tu auras besoin de la
   **Public Key** et de la **Private Key** plus tard.
4. Garde la page privée. La Private Key est un secret : ne la communique pas.

Les intitulés peuvent légèrement varier avec les changements de l'interface
EmailJS. C'est l'identifiant explicitement nommé *Private Key* qu'il faut
utiliser comme `EMAILJS_PRIVATE_KEY`, pas le mot de passe Outlook.

## Étape 2 — Ajouter Outlook comme service d'envoi

1. Dans le menu, ouvre **Email Services**, puis **Add New Service**.
2. Choisis **Outlook** (le fournisseur peut être présenté comme Outlook 365).
3. Lance **Connect Account**, puis connecte
   `hirondelleconjugaison@outlook.fr` dans la fenêtre Microsoft officielle.
4. Vérifie soigneusement l'adresse du compte affichée avant d'autoriser l'accès
   d'envoi demandé par EmailJS.
5. Termine avec **Create Service / Add Service** et donne au service un nom
   reconnaissable, par exemple `Hirondelle Outlook`.
6. Copie son **Service ID** dans un gestionnaire privé de notes, sans le publier.
7. Depuis EmailJS, envoie un test à ta propre adresse. Confirme que le message
   arrive et que l'expéditeur est la boîte Outlook attendue.

Si l'autorisation Microsoft échoue, recommence la connexion dans une fenêtre
privée après avoir fermé les sessions Microsoft inutiles. N'envoie jamais ton
mot de passe Outlook à EmailJS ou dans le chat. Si le fournisseur refuse
l'autorisation, suis le message affiché dans Microsoft/EmailJS ; ne désactive
pas les protections de sécurité du compte pour forcer la connexion.

## Étape 3 — Créer le modèle HTML

1. Ouvre **Email Templates** puis **Create New Template**.
2. Nomme-le `Hirondelle — emails du compte`.
3. Dans les réglages du modèle, remplis exactement :

| Champ EmailJS | Valeur |
| --- | --- |
| **To Email** | `{{to_email}}` |
| **From Name** | `Hirondelle Conjugaison` |
| **Reply To** | `{{reply_to}}` |
| **Subject** | `{{titre}}` |

4. Dans **Static Attachments** du modèle, téléverse
   [`../static/img/logo-email.png`](../static/img/logo-email.png). Conserve le
   nom `logo-email.png` comme Content ID : le modèle l'affiche avec
   `cid:logo-email.png`. L'image est embarquée dans l'email,
   pas chargée depuis un domaine externe. Voir aussi la
   [documentation EmailJS sur les images incorporées](https://www.emailjs.com/docs/user-guide/embedded-images/).
5. Dans l'éditeur de contenu, ouvre le mode **HTML / Code Editor** si
   nécessaire. Remplace le contenu par tout le fichier
   [`emailjs-template.html`](emailjs-template.html) (de `<!doctype html>` à
   `</html>`). Colle le code source HTML, pas le texte rendu par un navigateur.
6. Enregistre le modèle et copie son **Template ID**.
7. Dans **Template Settings**, vérifie que le destinataire et le sujet restent
   bien les variables ci-dessus après l'enregistrement.
8. N'active pas le suivi d'ouverture : le site n'en a pas besoin.

Le modèle utilise la syntaxe conditionnelle EmailJS/Handlebars :

- `{{#code}}...{{/code}}` masque le bloc de code pour les messages qui n'en ont
  pas ;
- `{{#cta_url}}...{{/cta_url}}` masque le bouton quand il n'y a pas d'action ;
- `{{#unsubscribe_url}}...{{/unsubscribe_url}}` montre le lien de désabonnement
  uniquement dans les rappels ;
- `{{#variable}}...{{else}}...{{/variable}}` prévoit une présentation de
  secours pendant les aperçus quand une valeur de test est vide.

Le corps `message_html` est préparé par le serveur avec échappement HTML du
texte, puis inséré comme HTML dans la carte. Les autres variables du modèle
utilisent les doubles accolades EmailJS, qui échappent leur contenu.

### Variables dynamiques utilisées

Le backend envoie les variables suivantes au modèle. Il n'est pas nécessaire
de les créer séparément dans EmailJS :

| Variable | Présence | Rôle |
| --- | --- | --- |
| `to_email` | Tous les messages | Adresse du destinataire |
| `reply_to` | Tous les messages | Adresse de réponse configurée |
| `titre` | Tous les messages | Objet et grand titre de la carte |
| `preheader` | Tous les messages | Texte d'aperçu dans la boîte de réception |
| `message` | Tous les messages | Version texte du corps |
| `message_html` | Tous les messages | Paragraphes HTML échappés, version affichée dans la carte |
| `code` | Vérification et récupération | Code temporaire ; le bloc est caché s'il est vide |
| `code_hint` | Vérification et récupération | Durée et usage du code |
| `cta_url` | Bienvenue, rappel, niveau et badge | URL du bouton ; bloc caché si vide |
| `cta_label` | Avec bouton | Libellé du bouton |
| `unsubscribe_url` | Rappel uniquement | Lien direct de désabonnement |

Ne modifie pas les noms des variables dans le modèle sans modifier le payload
dans `email_verification.py`.

### Valeurs de test pour l'aperçu EmailJS

Utilise des données fictives dans la fonction **Test** du modèle pour voir le
rendu. Ce sont seulement des exemples : ne les ajoute pas aux réglages de
production et n'envoie pas de code de test à un utilisateur.

```json
{
  "to_email": "hirondelleconjugaison@outlook.fr",
  "reply_to": "hirondelleconjugaison@outlook.fr",
  "titre": "Confirme ton adresse email",
  "preheader": "Encore une étape pour confirmer ton adresse.",
  "message": "Salut Camille,\n\nTu as demandé à créer un compte. Voici ton code.",
  "message_html": "<p>Salut Camille,</p><p>Tu as demandé à créer un compte. Voici ton code.</p>",
  "code": "482731",
  "code_hint": "Valable 15 minutes · utilisable une seule fois",
  "cta_url": "",
  "cta_label": "",
  "unsubscribe_url": ""
}
```

Pour prévisualiser un rappel plutôt qu'un code, remplace le sujet et le corps,
vide `code` et `code_hint`, puis utilise un faux lien de
désabonnement tel que `https://example.invalid/desabonnement/apercu`. Ce domaine
fictif ne fonctionne pas : il sert uniquement à voir le lien dans l'aperçu et
ne doit pas être cliqué. Pour tout **envoi réel de test**, `to_email` doit être
une adresse de réception que tu contrôles.

## Étape 4 — Ajouter les clés dans Render

1. Ouvre le service web Hirondelle dans Render.
2. Ouvre **Environment** (ou **Environment Variables**).
3. Ajoute ou remplace les variables ci-dessous par les valeurs du **nouveau**
   compte EmailJS :

| Variable Render | Valeur à copier depuis |
| --- | --- |
| `EMAILJS_SERVICE_ID` | Service ID du service Outlook créé à l'étape 2 |
| `EMAILJS_TEMPLATE_ID` | Template ID du modèle créé à l'étape 3 |
| `EMAILJS_PUBLIC_KEY` | Public Key du nouveau compte EmailJS |
| `EMAILJS_PRIVATE_KEY` | Private Key du nouveau compte EmailJS |
| `EMAILJS_REPLY_TO` | `hirondelleconjugaison@outlook.fr` |

4. Enregistre les modifications et laisse Render redémarrer/déployer le service.
5. Attends que le dernier déploiement soit **Live** avant de tester le site.

N'ajoute pas les clés au dépôt Git ou au fichier `.env` suivi par Git. Render
doit être le seul emplacement de configuration de production. Si les variables
de l'ancien compte sont présentes, remplace leur valeur ; les noms restent les
mêmes.

## Étape 5 — Faire les tests réels dans le bon ordre

### A. Tester la livraison de base

Depuis le tableau EmailJS, envoie un test avec une adresse de réception que tu
contrôles. Vérifie l'expéditeur, le sujet, l'affichage sur mobile, les liens et
la réception dans Outlook ou un autre fournisseur.

### B. Tester l'inscription

1. Utilise une adresse de test que tu contrôles et qui n'a pas déjà de compte.
2. Lance une inscription sur Hirondelle.
3. Vérifie que le message **Confirme ton adresse email** arrive.
4. Saisis le vrai code reçu sur la page du site ; il expire après 15 minutes.
5. Vérifie que l'email de bienvenue arrive après la validation.

Ne partage pas ce code : un vrai code reçu à l'inscription donne accès à
l'activation du compte.

### C. Tester la récupération et l'avis de sécurité

1. Sur un compte de test utilisant la connexion par email, ouvre **Mot de passe
   oublié**.
2. Vérifie la réception du code de réinitialisation.
3. Termine réellement la réinitialisation avec ce code.
4. Vérifie ensuite l'avis **Ton mot de passe a été modifié**.

La réponse de la page reste volontairement neutre, même lorsqu'aucun compte ne
correspond à l'adresse, pour éviter de révéler quelles adresses sont inscrites.

### D. Tester la suppression de compte

Fais ce test uniquement avec un compte jetable créé pour le test : la
suppression est définitive. Confirme que l'email de suppression arrive après la
suppression du compte.

### E. Tester le rappel sans envoyer une vraie relance générale

N'appelle pas `/admin/envoyer-relances` pour tester : cette route peut envoyer
un message à tous les comptes éligibles. Le rendu peut être vérifié avec les
valeurs fictives de l'aperçu EmailJS. Pour tester une livraison réelle, utilise
un compte de test isolé et une méthode de test réservée à cette adresse ; ne
force pas l'envoi général à tous les utilisateurs.

## Étape 6 — Vérifier les journaux

- Dans Render, ouvre les journaux du dernier déploiement et cherche `[ERREUR
  EMAIL]` ou `[ATTENTION] Échec envoi email`.
- Dans EmailJS, vérifie l'historique des emails envoyés et le message d'erreur
  associé aux échecs.
- Dans la boîte de test, vérifie **Courrier indésirable**, **Autres** et les
  règles de tri.
- Vérifie que l'adresse Outlook connectée au service est toujours autorisée
  dans EmailJS.

## Dépannage

| Symptôme | Vérifications |
| --- | --- |
| Le site indique que l'envoi a échoué | Vérifie que les quatre variables `EMAILJS_*` requises sont renseignées, puis regarde les logs Render. |
| EmailJS répond que le service n'existe pas | `EMAILJS_SERVICE_ID` vient-il bien du nouveau compte ? |
| EmailJS répond que le modèle n'existe pas | Vérifie `EMAILJS_TEMPLATE_ID` et que le modèle a été enregistré. |
| Erreur d'authentification EmailJS | Vérifie la Public Key et la Private Key du nouveau compte, sans espace copié avant/après. |
| Le test EmailJS passe mais pas le site | Vérifie l'environnement Render, le dernier redéploiement et les noms exacts des variables. |
| Le mail arrive sans le bon sujet ou sans destinataire | Vérifie **Subject = `{{titre}}`** et **To Email = `{{to_email}}`** dans le modèle. |
| Le code ou le bouton a disparu | Vérifie que le modèle HTML a été copié en entier, avec les balises conditionnelles et les variables intactes. |
| Le bouton est visible mais ne fonctionne pas | Vérifie les URL `/quiz` ou le lien de rappel dans le corps du courriel reçu ; ne teste pas un lien d'aperçu vide. |
| Le message va dans les spams | Vérifie le compte expéditeur, les limites d'envoi Outlook et les recommandations EmailJS/Microsoft. N'augmente pas la fréquence des envois pour contourner un filtre. |
| Outlook a besoin d'une nouvelle autorisation | Reconnecte le compte dans **Email Services** via Microsoft et renvoie un test depuis EmailJS. |

## Étape 7 — Retirer l'ancien compte

Ne désactive pas l'ancien service avant que le nouveau soit validé. Après les
tests de livraison, d'inscription et de récupération :

1. vérifie que les quatre clés Render sont celles du nouveau compte ;
2. confirme que le dernier déploiement Render est sain ;
3. désactive l'ancien service Outlook/EmailJS dans l'ancien compte ;
4. si tu n'en as plus besoin, retire ensuite l'ancien service et révoque son
   accès selon les options du fournisseur.

La désactivation de l'ancien service n'est pas nécessaire au fonctionnement du
nouveau. Garde un moyen de revenir à l'ancien service jusqu'à confirmation que
les messages essentiels arrivent correctement.
