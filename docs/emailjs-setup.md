# Mettre les emails d’Hirondelle en service avec EmailJS

Ce guide configure **un nouveau compte EmailJS**, relié à
`hirondelleconjugaison@outlook.fr`. Le site utilise un service Outlook et un
modèle partagé, avec son logo incorporé. Suis les étapes dans l’ordre et garde
l’ancien service disponible jusqu’à la fin des tests.

> **État actuel :** le code et le modèle sont prêts dans le dépôt. La liaison au
> nouveau compte EmailJS et les variables Render doivent encore être configurées
> dans leurs tableaux de bord. Les emails ne sont pas réellement envoyés tant
> que cette configuration n’est pas terminée.

## Ce que tu vas configurer

1. Un service EmailJS connecté à la boîte Outlook.
2. Un modèle HTML responsive contenant le logo.
3. Quatre clés EmailJS enregistrées comme variables secrètes dans Render.
4. Des tests d’inscription et de récupération avant la désactivation de l’ancien
   service.

Le même modèle s’adapte à six événements : confirmation d’adresse, bienvenue,
code de réinitialisation, avis de changement de mot de passe, confirmation de
suppression du compte et rappel avec désabonnement. Le texte change selon
l’action ; le rendu reste volontairement simple : logo, message, code ou bouton
utile, puis liens légaux.

Le design suit les principes de sobriété des
[emails transactionnels de Tabular](https://tabular.email/blog/how-to-design-transactional-emails)
et des [exemples minimalistes de NitroSend](https://nitrosend.com/email-examples/style/minimal).

## À préparer

- L’accès à `hirondelleconjugaison@outlook.fr`.
- L’accès au nouveau compte [EmailJS](https://dashboard.emailjs.com/).
- L’accès au service web Hirondelle dans [Render](https://dashboard.render.com/).
- Une boîte de réception de test que tu contrôles.
- Le dépôt Hirondelle, pour télécharger les fichiers indiqués ci-dessous.

Ne transmets jamais un mot de passe Outlook, une clé privée EmailJS ou un secret
Render dans Git, une capture non masquée ou un message.

## 1. Créer le compte EmailJS et connecter Outlook

1. Crée ou ouvre le **nouveau** compte EmailJS.
2. Dans **Email Services**, clique sur **Add New Service**.
3. Sélectionne **Outlook** (parfois affiché comme Outlook 365).
4. Clique sur **Connect Account** et connecte
   `hirondelleconjugaison@outlook.fr` dans la fenêtre Microsoft officielle.
5. Vérifie l’adresse du compte Microsoft et autorise la connexion demandée par
   EmailJS.
6. Termine l’ajout du service. Tu peux le nommer `Hirondelle Outlook`.
7. Note son **Service ID** dans un endroit privé.
8. Envoie un email de test depuis EmailJS vers une adresse que tu consultes.
   Vérifie que le message arrive et que l’expéditeur est bien la nouvelle boîte
   Outlook.

Le mot de passe Outlook ne va jamais dans le code ni dans Render : la connexion
du fournisseur se fait par l’autorisation Microsoft affichée par EmailJS. Si
cette autorisation échoue, lis le message Microsoft/EmailJS et reconnecte le
bon compte ; ne désactive pas la sécurité Microsoft pour forcer la connexion.

Les boîtes Outlook personnelles conviennent aux petits volumes transactionnels.
Évite les campagnes en masse et les envois non sollicités. Les limites exactes
dépendent de Microsoft et de l’offre EmailJS.

## 2. Créer le modèle d’email

Dans **Email Templates**, clique sur **Create New Template** et nomme le modèle
`Hirondelle — emails du compte`.

Configure ces champs exactement :

| Champ du modèle | Valeur |
| --- | --- |
| To Email | `{{to_email}}` |
| From Name | `Hirondelle Conjugaison` |
| Reply To | `{{reply_to}}` |
| Subject | `{{titre}}` |

### Logo (aucun upload EmailJS requis)

Le logo est déjà publié avec le site à
`https://hirondelleconjugaison.onrender.com/static/img/logo-email.png`. Le
modèle charge cette image depuis cette adresse publique : il n'y a **aucune
pièce jointe à téléverser dans EmailJS**, aucun Content ID à configurer et aucun
forfait EmailJS payant à prendre pour l'image.

Le nom « Hirondelle Conjugaison » reste écrit à côté du logo. Si une boîte mail
bloque les images distantes, ce texte reste visible ; le destinataire pourra
autoriser l'affichage des images s'il le souhaite. L'image provient du domaine
du site, pas d'un service externe de suivi.

### Coller le HTML

1. Dans l’éditeur de contenu, ouvre **HTML / Code Editor** (le bouton `<>`).
2. Remplace tout le contenu de l’éditeur par le code complet de
   [`emailjs-template.html`](emailjs-template.html), depuis `<!doctype html>`
   jusqu’à `</html>`.
3. Colle le **code source** du fichier, pas la page affichée par un navigateur.
4. Enregistre le modèle et note son **Template ID**.
5. Rouvre **Template Settings** et vérifie que les champs To Email, From Name,
   Reply To et Subject n’ont pas été remplacés.
6. Laisse le suivi des ouvertures désactivé : le site n’en a pas besoin.

N’ajoute pas de deuxième bouton, de bannière ou de texte promotionnel : le
modèle est conçu pour un message court et une action principale.

### Variables utilisées par le modèle

Elles sont envoyées automatiquement par le site ; il n’y a pas d’autre variable
à créer dans EmailJS.

| Variable | Usage |
| --- | --- |
| `to_email` | Destinataire |
| `reply_to` | Adresse à laquelle répondre |
| `titre` | Sujet et titre du message |
| `preheader` | Aperçu court visible dans certaines boîtes de réception |
| `message` | Version texte du corps |
| `message_html` | Corps HTML préparé et échappé côté serveur |
| `code` | Code temporaire ; le bloc est caché s’il est vide |
| `code_hint` | Durée de validité du code |
| `cta_url` | URL du bouton facultatif |
| `cta_label` | Libellé du bouton |
| `unsubscribe_url` | Lien de désabonnement des rappels uniquement |

Le modèle utilise les blocs conditionnels EmailJS `{{#code}}`, `{{#cta_url}}`
et `{{#unsubscribe_url}}`. Ils masquent les sections inutiles à chaque type
d’email. Les doubles accolades échappent les valeurs ; `message_html` est
construit côté serveur en échappant le texte avant de l’insérer en HTML.

Pour en savoir plus sur les variables, consulte la documentation EmailJS sur
les [variables dynamiques des modèles](https://www.emailjs.com/docs/user-guide/dynamic-variables-templates/).

## 3. Prévisualiser le modèle avec des données de test

Dans l’aperçu/test du modèle, utilise des valeurs fictives pour vérifier le
rendu. Elles servent uniquement à la prévisualisation : ne les ajoute pas aux
variables Render et ne les envoie pas à un vrai utilisateur.

Exemple pour l’email de confirmation :

```json
{
  "to_email": "hirondelleconjugaison@outlook.fr",
  "reply_to": "hirondelleconjugaison@outlook.fr",
  "titre": "Confirme ton adresse email",
  "preheader": "Confirme ton adresse pour terminer ton inscription.",
  "message": "Salut Camille,\n\nVoici le code pour confirmer ton adresse.",
  "message_html": "<p>Salut Camille,</p><p>Voici le code pour confirmer ton adresse.</p>",
  "code": "482731",
  "code_hint": "Valable 15 minutes · utilisable une seule fois",
  "cta_url": "",
  "cta_label": "",
  "unsubscribe_url": ""
}
```

Pour prévisualiser le message de bienvenue, vide `code` et `code_hint`, puis
fournis un faux `cta_url` et `cta_label`. Pour un rappel, vide aussi le code et
ajoute `unsubscribe_url`, par exemple
`https://example.invalid/desabonnement/apercu`. Ce domaine `.invalid` est
volontairement fictif : ne clique pas sur ce lien.

Les valeurs de secours du HTML évitent les trous disgracieux si un champ est
vide dans l’aperçu. Pour un **envoi réel**, utilise uniquement une adresse de
réception que tu contrôles ; le code de test ci-dessus n’est pas un code de
connexion.

## 4. Ajouter les clés du nouveau compte dans Render

Dans Render, ouvre le service web Hirondelle, puis **Environment** ou
**Environment Variables**. Ajoute ou remplace ces variables avec les valeurs
du **nouveau** compte EmailJS :

| Nom exact dans Render | Valeur à copier |
| --- | --- |
| `EMAILJS_SERVICE_ID` | Service ID du service Outlook |
| `EMAILJS_TEMPLATE_ID` | Template ID du modèle partagé |
| `EMAILJS_PUBLIC_KEY` | Public Key du nouveau compte |
| `EMAILJS_PRIVATE_KEY` | Private Key du nouveau compte |
| `EMAILJS_REPLY_TO` | `hirondelleconjugaison@outlook.fr` |

Les quatre premières variables sont obligatoires. `EMAILJS_REPLY_TO` est
facultative dans le code, mais ajoute-la pour fixer clairement l’adresse de
réponse.

Pour les trouver :

- **Service ID** : page **Email Services**, sur la fiche du service Outlook ;
- **Template ID** : page **Email Templates**, sur le modèle créé ;
- **Public Key** et **Private Key** : paramètres **Account / General** du
  nouveau compte EmailJS.

Enregistre les variables dans Render et attends que le déploiement/redémarrage
soit terminé. Vérifie que le dernier déploiement est **Live**. Ne mets jamais
les clés dans le dépôt, un fichier suivi par Git ou une capture. Le mot de
passe Outlook n’est pas une de ces clés.

## 5. Tester les vrais parcours, sans envoyer de campagne

Fais les tests dans cet ordre, avec une boîte que tu contrôles.

### Test A — Inscription

1. Utilise une adresse de test qui n’a pas encore de compte.
2. Lance une inscription sur Hirondelle.
3. Vérifie que l’email **Confirme ton adresse email** arrive.
4. Vérifie le code, puis saisis-le sur la page d’inscription. Il expire après
   15 minutes.
5. Après activation, vérifie que l’email de bienvenue arrive.

N’envoie ni ne partage le code réel reçu : il permet de terminer l’inscription.

### Test B — Mot de passe

1. Sur un compte de test utilisant un mot de passe, ouvre **Mot de passe oublié**.
2. Vérifie que le code de réinitialisation arrive.
3. Termine le changement du mot de passe avec ce code.
4. Vérifie l’email **Ton mot de passe a été modifié**.

La réponse affichée sur la page reste volontairement neutre, même si l’adresse
n’est liée à aucun compte ; cela évite de révéler les adresses inscrites.

### Test C — Suppression de compte

Utilise uniquement un compte jetable créé pour le test : cette action est
définitive. Supprime ce compte, puis vérifie que le message de confirmation
arrive.

### Rappel d’activité

Ne teste **pas** le rappel en appelant `/admin/envoyer-relances` : cette route
peut envoyer un vrai message à tous les comptes éligibles. Pour vérifier le
rendu, utilise l’aperçu EmailJS avec les fausses valeurs ci-dessus. Ne déclenche
pas de campagne générale pour tester le modèle.

## 6. Vérifier les erreurs si un email n’arrive pas

1. Dans **Render → Logs**, cherche `[EMAIL_DIAG]` et compare les lignes qui
   partagent le même `id`. La trace suit l'inscription, la création du code,
   la configuration EmailJS et la réponse de l'API. Une réponse `status=200`
   signifie qu'EmailJS a accepté la requête ; vérifie ensuite son historique et
   les dossiers de la boîte de réception.
2. Si la trace indique `configuration_checked configured=False`, les noms des
   variables manquantes sont affichés, jamais leurs valeurs. Si elle indique
   `response_received status=...`, le message du fournisseur est journalisé
   avec les adresses masquées. `request_failed` signale une erreur réseau ou
   une dépendance indisponible.
3. Dans EmailJS, vérifie l’historique des tentatives et l’erreur renvoyée.
4. Vérifie Courrier indésirable, les autres onglets et les règles de tri de la
   boîte de test.
5. Assure-toi que le service Outlook est encore connecté au bon compte.

| Symptôme | À vérifier |
| --- | --- |
| Le site annonce un échec d’envoi | Les quatre variables EmailJS requises existent dans l’environnement Render et le dernier déploiement est actif. |
| Service introuvable | `EMAILJS_SERVICE_ID` provient du nouveau compte, pas de l’ancien. |
| Modèle introuvable | `EMAILJS_TEMPLATE_ID` est celui du modèle enregistré dans le nouveau compte. |
| Erreur d’authentification | Vérifie la Public Key et la Private Key du nouveau compte ; ne colle pas d’espace avant ou après les valeurs. |
| EmailJS fonctionne, le site non | Vérifie les variables Render, puis attends la fin du redéploiement. |
| Destinataire ou sujet vide | Dans le modèle, **To Email** doit être `{{to_email}}` et **Subject** `{{titre}}`. |
| Logo absent | Vérifie que l'adresse `https://hirondelleconjugaison.onrender.com/static/img/logo-email.png` s'ouvre dans un navigateur. Certaines boîtes masquent les images distantes par défaut. |
| Code ou bouton absent | Le HTML complet est dans l’éditeur et les variables/blocs conditionnels n’ont pas été renommés. |
| Bouton sans action | Le modèle de prévisualisation peut avoir un lien vide ; dans l’email réel, vérifie `cta_url`. |
| Email classé comme spam | Confirme l’expéditeur Outlook et respecte les limites d’envoi Microsoft/EmailJS ; n’augmente pas la fréquence pour contourner un filtre. |
| Outlook demande une nouvelle autorisation | Reconnecte le bon compte via **Email Services** et renvoie un test. |

## 7. Désactiver l’ancien service seulement après validation

Une fois les tests d’inscription, de récupération et de réception réussis :

1. confirme que Render contient les identifiants du nouveau compte ;
2. vérifie que le site est redéployé et que les emails arrivent depuis
   `hirondelleconjugaison@outlook.fr` ;
3. connecte-toi à l’ancien compte EmailJS et désactive son ancien service ;
4. si tu n’en as plus besoin, retire ensuite l’ancien service et révoque son
   accès selon les options du fournisseur.

L’application ne dépend plus des identifiants de l’ancien compte dès que les
variables Render ont été remplacées. Garde toutefois l’ancien service jusqu’à
la fin des vérifications pour pouvoir revenir en arrière en cas de problème.
