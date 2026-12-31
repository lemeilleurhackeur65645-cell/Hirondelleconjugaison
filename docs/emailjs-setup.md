# Guide de configuration EmailJS

Ce guide relie l'application Hirondelle Conjugaison à EmailJS et configure le
nouveau modèle. Le HTML à utiliser est
[`emailjs-template.html`](emailjs-template.html). L'application envoie les
emails côté serveur via l'API EmailJS ; aucune clé privée ne doit être placée
dans le navigateur. Le dépôt ne synchronise pas le modèle avec EmailJS :
recopie le HTML complet dans le compte EmailJS après chaque modification.

## 1. Créer le service d'envoi

1. Dans EmailJS, crée un **Email Service** et connecte l'adresse ou le
   fournisseur qui enverra les emails.
2. Vérifie l'adresse d'expédition et les réglages demandés par ce fournisseur.
   Utilise une adresse dont tu contrôles le domaine pour améliorer la
   délivrabilité.
3. Copie l'identifiant du service (généralement `service_...`).

## 2. Créer le modèle

Dans **Email Templates**, crée un template, puis règle ses champs ainsi :

| Champ du template | Valeur |
| --- | --- |
| To Email | `{{to_email}}` |
| From Name | `Hirondelle Conjugaison` |
| From Email | L'adresse d'expédition vérifiée de ton service |
| Reply To | `{{reply_to}}` |
| Subject | `{{titre}}` |
| Content / HTML | Colle tout le contenu de `emailjs-template.html` dans l'éditeur de code HTML |

Enregistre le template et copie son identifiant (généralement `template_...`).
Ne retire pas les blocs `{{#is_...}}`, leurs balises de fermeture, ni les
accolades triples de `{{{message_html}}}` : le modèle s'en sert pour choisir
la variante et afficher le texte HTML formaté. Le serveur intègre le code
directement dans `message_html` lorsqu'il envoie un code de confirmation ou de
réinitialisation. Ne rajoute pas un second bloc conditionnel `{{#code}}` :
cela pourrait masquer le code si la condition de variante est mal configurée.

## 3. Ajouter les variables au serveur

Sur Render, ouvre le service web de l'application, puis **Environment** et
ajoute les variables ci-dessous. Les identifiants `service_...`, `template_...`
et les clés sont à copier depuis ton propre compte EmailJS ; ne les inscris
jamais dans le dépôt, le template, une capture ou un message public.

| Variable Render | Valeur | Obligatoire |
| --- | --- | --- |
| `EMAILJS_SERVICE_ID` | Identifiant du service créé à l'étape 1 | Oui |
| `EMAILJS_TEMPLATE_ID` | Identifiant du template créé à l'étape 2 | Oui |
| `EMAILJS_PUBLIC_KEY` | Public Key EmailJS | Oui |
| `EMAILJS_PRIVATE_KEY` | Private Key EmailJS | Oui |
| `EMAILJS_REPLY_TO` | Adresse qui recevra les réponses | Non |

Les clés se trouvent dans les paramètres de compte / API Keys EmailJS. La
Private Key est utilisée uniquement par le serveur. Si `EMAILJS_REPLY_TO` est
absente, l'application utilise `CONTACT_EMAIL`, puis
`hirondelleconjugaison@outlook.fr` comme dernière valeur de repli.

Après avoir enregistré les variables, redémarre ou redéploie le service Render
pour que l'application les recharge. Le code envoie la Public Key comme
`user_id` et la Private Key comme `accessToken` à l'API EmailJS.

## 4. Prévisualiser les variantes

Dans l'aperçu EmailJS, prépare des données de test et vérifie chaque indicateur
ci-dessous. Active un seul indicateur `is_...` à la fois :

| Indicateur actif | Données utiles pour l'aperçu |
| --- | --- |
| `is_generic` | `titre`, `preheader`, `message_html` |
| `is_signup_code` | `titre`, `preheader`, `message_html` avec un code de test intégré |
| `is_reset_code` | `titre`, `preheader`, `message_html` avec un code de test intégré |
| `is_welcome` | `message_html`, `cta_url`, `cta_label` |
| `is_streak` | `streak_days: 7`, `cta_url`, `cta_label`, `unsubscribe_url` |
| `is_level` | `level: 4`, `cta_url`, `cta_label` |
| `is_badge` | `badge_name`, `cta_url`, `cta_label` |
| `is_security` | `titre`, `message_html` |

Pour les autres indicateurs, utilise `false`. `message_html` doit contenir
le contenu de test complet ; pour les deux variantes de code, inclus le code
dans le contenu comme le fait l'application. Les variables communes sont
`to_email`, `reply_to`, `titre`, `preheader`, `message_html`, `cta_url`,
`cta_label` et `unsubscribe_url`. Un bouton s'affiche seulement si `cta_url`
et `cta_label` sont tous deux renseignés ; le lien de désabonnement est
spécifique aux relances.

## 5. Faire un essai réel

Utilise d'abord une adresse que tu contrôles, puis :

1. Inscris un compte de test et vérifie que le code arrive, qu'il est lisible
   sur téléphone et qu'il permet de terminer l'inscription.
2. Vérifie la réception du message de bienvenue après confirmation du compte.
3. Pour un compte de test existant, essaie la réinitialisation du mot de passe.
4. Contrôle les journaux Render : les événements `[EMAIL_DIAG]` indiquent le
   résultat de l'appel sans journaliser les codes ou les clés. Un succès
   EmailJS confirme l'acceptation de l'API, pas le rendu ni la livraison.
5. Vérifie aussi le rendu sur mobile et dans Outlook. L'en-tête utilise une
   initiale typographique plutôt qu'une image : le logo ne dépend plus du
   chargement d'une image distante, souvent bloqué par les messageries.
   Les aperçus EmailJS ne remplacent pas cet essai de bout en bout.

Les emails de relance, de niveau, de badge et de sécurité sont déclenchés par
des événements de l'application ; leur aperçu dans EmailJS ne les envoie pas.
Ne déclenche pas de relances de production uniquement pour les tester. Le
modèle ne change ni les règles de déclenchement ni les délais.

## Dépannage

- **Configuration EmailJS manquante** : vérifie les quatre variables
  obligatoires dans Render, sans espaces ajoutés, puis redémarre le service.
- **Erreur API ou email absent** : vérifie les IDs, les clés, le service
  d'envoi, l'adresse d'expédition vérifiée et les quotas de ton compte EmailJS.
  Regarde aussi les spams et les journaux Render.
- **Code absent** : recopie le HTML actuel depuis ce dépôt dans EmailJS, vérifie
  que le corps contient exactement `{{{message_html}}}`, puis refais un essai
  d'inscription. Le code est construit dans cette variable et ne dépend pas
  d'un bloc conditionnel du template.
- **Mauvais bloc affiché** : confirme que le nom de l'indicateur correspond
  exactement à celui du tableau et qu'un seul `is_...` vaut `true`.
- **Bouton ou lien de désabonnement absent** : vérifie que ses URL sont
  renseignées par l'application ; le bouton exige également `cta_label`.

## Références de conception

Le modèle utilise des tableaux et des styles en ligne pour les clients email,
avec un empilement mobile progressif. Les textes courants et les liens gardent
un contraste d'au moins 4,5:1 sur leurs fonds prévus ; le pied de page reste
sans bandeau. Les rappels sont formulés sans culpabiliser. Les recherches de
Duolingo citées concernent les notifications récurrentes, pas spécifiquement
les emails, et ne sont donc pas présentées comme une preuve d'efficacité email.

Références : [variables conditionnelles EmailJS](https://www.emailjs.com/docs/user-guide/dynamic-variables-templates/),
[API EmailJS](https://www.emailjs.com/docs/rest-api/send/),
[compatibilité CSS de Gmail](https://developers.google.com/workspace/gmail/design/css),
[recherche Duolingo sur les rappels récurrents](https://research.duolingo.com/papers/yancey.kdd20.pdf)
et [contraste WCAG](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html).
Les [exemples d'emails Duolingo](https://nitrosend.com/email-examples/brands/duolingo)
ont aussi inspiré les visuels de progression personnalisés.
