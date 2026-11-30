# Configurer les emails avec un nouveau compte EmailJS

Hirondelle utilise **un modèle EmailJS responsive partagé** pour ses messages
de compte. Le site remplit le sujet, le texte, le code facultatif, le bouton
facultatif et le lien de désabonnement. Aucun ancien identifiant EmailJS n'est
nécessaire.

## 1. Connecter Outlook dans EmailJS

1. Crée ou ouvre le nouveau compte sur [EmailJS](https://dashboard.emailjs.com/).
2. Dans **Email Services**, ajoute un service **Outlook** et connecte
   `hirondelleconjugaison@outlook.fr`.
3. Envoie un email de test depuis EmailJS et vérifie qu'il arrive dans une boîte
   de réception à laquelle tu as accès.
4. Copie le **Service ID** affiché pour ce nouveau service.

## 2. Créer le modèle partagé

1. Dans **Email Templates**, crée un modèle nommé `Hirondelle — messages de
   compte`.
2. Configure les champs du modèle comme suit :
   - **To Email** : `{{to_email}}`
   - **From Name** : `Hirondelle Conjugaison`
   - **Reply To** : `{{reply_to}}`
   - **Subject** : `{{titre}}`
   - **Content** : copie-colle tout le contenu de
     [`emailjs-template.html`](emailjs-template.html) dans l'éditeur HTML.
3. Enregistre le modèle et copie son **Template ID**.
4. Dans **Account → General**, copie la **Public Key** et crée/récupère la
   **Private Key** pour l'API.

Le modèle utilise les variables EmailJS `{{#code}}` et `{{#cta_url}}` pour
masquer automatiquement les blocs non pertinents, et `{{#unsubscribe_url}}`
pour afficher le désabonnement uniquement dans les rappels. `message_html` est
généré côté serveur avec échappement du texte, puis inséré comme HTML dans la
carte.

## 3. Enregistrer les identifiants dans Render

Dans le service web Render, ouvre **Environment** et ajoute ou remplace ces
variables avec les valeurs du **nouveau** compte EmailJS :

| Variable Render | Valeur |
| --- | --- |
| `EMAILJS_SERVICE_ID` | Service ID du service Outlook |
| `EMAILJS_TEMPLATE_ID` | Template ID du modèle partagé |
| `EMAILJS_PUBLIC_KEY` | Public Key du nouveau compte |
| `EMAILJS_PRIVATE_KEY` | Private Key du nouveau compte |
| `EMAILJS_REPLY_TO` | `hirondelleconjugaison@outlook.fr` (facultatif) |

Enregistre les changements pour déclencher un redéploiement. Ne place jamais ces
clés dans Git, le code source, une capture non masquée ou un message public.

## 4. Tester avant de désactiver l'ancien compte

Après le redéploiement, vérifie au minimum :

- l'inscription : code de confirmation, puis email de bienvenue ;
- mot de passe oublié : code de réinitialisation, puis avis de changement ;
- la suppression du compte : email de confirmation de suppression ;
- un rappel de test : bouton principal et lien de désabonnement visibles.

Le rappel réel part uniquement pour les comptes éligibles au cron configuré.
Ne déclenche pas la route de relance générale pour un simple test.

Quand ces tests arrivent depuis `hirondelleconjugaison@outlook.fr`, tu peux
retirer ou désactiver l'ancien service dans l'ancien compte EmailJS. Le code du
site ne dépend pas de cet ancien compte.

## Messages prévus

- **Confirmation d'adresse** : code à usage unique, durée de validité et rappel
  de ne pas le partager.
- **Bienvenue** : étapes de départ, entraînement et espace de progression.
- **Mot de passe oublié** : code, expiration et consigne si la demande n'est pas
  reconnue.
- **Mot de passe modifié** : avis de sécurité envoyé après un changement réussi.
- **Compte supprimé** : confirmation après effacement des données actives.
- **Rappel d'activité** : reprise sans culpabilisation, avec désabonnement
  direct et séparé du bouton d'entraînement.

Les messages de badge et de niveau restent disponibles dans le code, mais ne
sont pas envoyés automatiquement afin d'éviter une avalanche d'emails non
sollicités.
