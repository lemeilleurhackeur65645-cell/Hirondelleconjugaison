import io
import os
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from flask import g

os.environ["SECRET_KEY"] = "unit-test-session-secret"
os.environ["DATABASE_URL"] = "sqlite:////tmp/hirondelle-tests.db"
os.environ["ADMIN_EMAIL"] = "admin@example.test"

import main
from models import AgregatVerbe, CodeVerification, MessageTicket, ReponseRecente, Ticket, User, db


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        main.app.config.update(
            TESTING=True,
            WTF_CSRF_ENABLED=False,
            SESSION_COOKIE_SECURE=False,
        )
        self.app_context = main.app.app_context()
        self.app_context.push()
        db.drop_all()
        db.create_all()
        main.limiter.reset()
        self.client = main.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def test_missing_secret_key_fails_startup(self):
        env = os.environ.copy()
        env.pop("SECRET_KEY", None)
        env["DATABASE_URL"] = "sqlite:////tmp/hirondelle-missing-secret.db"
        result = subprocess.run(
            [sys.executable, "-c", "import main"],
            cwd=Path(main.__file__).parent,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SECRET_KEY doit être définie", result.stderr)

    def test_registration_verification_and_login(self):
        with patch("email_verification.envoyer_email", return_value=(True, None)):
            response = self.client.post(
                "/inscription",
                data={
                    "email": "eleve@example.test",
                    "nom": "Élève",
                    "password": "un-mot-de-passe",
                    "age_ok": "1",
                    "conditions_ok": "1",
                },
            )
            self.assertEqual(response.status_code, 302)
            code = CodeVerification.query.filter_by(email="eleve@example.test").one()
            response = self.client.post(
                "/verifier-inscription",
                data={"code": code.code},
            )

        self.assertEqual(response.status_code, 302)
        user = User.query.filter_by(email="eleve@example.test").one()
        self.assertTrue(user.email_verifie)
        self.assertNotEqual(user.password_hash, "un-mot-de-passe")

        login_client = main.app.test_client()
        response = login_client.post(
            "/connexion",
            data={"email": user.email, "password": "un-mot-de-passe"},
        )
        self.assertEqual(response.status_code, 302)

    def test_email_delivery_fails_explicitly_when_emailjs_is_unconfigured(self):
        import email_verification

        with patch.multiple(
            email_verification,
            EMAILJS_SERVICE_ID=None,
            EMAILJS_TEMPLATE_ID=None,
            EMAILJS_PUBLIC_KEY=None,
            EMAILJS_PRIVATE_KEY=None,
        ):
            sent, error = email_verification.envoyer_email(
                "recipient@example.test",
                "Test",
                "Message de test",
            )

        self.assertFalse(sent)
        self.assertIn("EMAILJS_SERVICE_ID", error)
        self.assertIn("EMAILJS_PRIVATE_KEY", error)

    def test_signup_email_logs_each_stage_without_logging_sensitive_values(self):
        import email_verification

        logs = io.StringIO()
        with patch.multiple(
            email_verification,
            EMAILJS_SERVICE_ID="service_new",
            EMAILJS_TEMPLATE_ID="template_new",
            EMAILJS_PUBLIC_KEY="public_new",
            EMAILJS_PRIVATE_KEY="private_new",
        ), patch("requests.post") as send, redirect_stdout(logs):
            send.return_value.status_code = 400
            send.return_value.text = "Invalid recipient eleve@example.test"
            response = self.client.post(
                "/inscription",
                data={
                    "email": "eleve@example.test",
                    "nom": "Élève",
                    "password": "un-mot-de-passe",
                    "age_ok": "1",
                    "conditions_ok": "1",
                },
            )

        output = logs.getvalue()
        self.assertEqual(response.status_code, 302)
        for event in (
            "registration_request_received",
            "registration_consents_valid",
            "registration_input_validated",
            "password_hashed",
            "signup_email_flow_started",
            "signup_verification_started",
            "verification_code_stored",
            "request_started",
            "response_received status=400",
            "signup_verification_email_failed",
            "signup_email_flow_failed",
        ):
            self.assertIn(event, output)
        self.assertIn("[adresse masquée]", output)
        self.assertNotIn("eleve@example.test", output)
        self.assertNotIn("un-mot-de-passe", output)
        code = CodeVerification.query.filter_by(email="eleve@example.test").one().code
        params = send.call_args.kwargs["json"]["template_params"]
        self.assertEqual(params["code"], code)
        self.assertTrue(params["is_signup_code"])
        self.assertIn("Bonjour Élève,", params["message"])
        self.assertIn("Si vous n'êtes pas à l'origine de ce mail, veuillez l'ignorer.", params["message"])
        self.assertIn(f">{code}</strong>", params["message_html"])
        self.assertEqual(params["message_html"].count(code), 1)
        self.assertNotIn(code, output)

    def test_reset_code_is_rendered_in_the_message_body(self):
        import email_verification

        user = User(email="reset@example.test", methode_connexion="email")
        db.session.add(user)
        db.session.commit()

        with patch.multiple(
            email_verification,
            EMAILJS_SERVICE_ID="service_new",
            EMAILJS_TEMPLATE_ID="template_new",
            EMAILJS_PUBLIC_KEY="public_new",
            EMAILJS_PRIVATE_KEY="private_new",
        ), patch("requests.post") as send:
            send.return_value.status_code = 200
            send.return_value.text = "OK"
            sent, _ = email_verification.creer_code_reset_password(db, user.email)

        self.assertTrue(sent)
        code = CodeVerification.query.filter_by(
            email=user.email, type="reset_password"
        ).one().code
        params = send.call_args.kwargs["json"]["template_params"]
        self.assertTrue(params["is_reset_code"])
        self.assertIn("Bonjour,", params["message"])
        self.assertIn("Si vous n'êtes pas à l'origine de ce mail, veuillez l'ignorer.", params["message"])
        self.assertIn(f">{code}</strong>", params["message_html"])
        self.assertEqual(params["message_html"].count(code), 1)

    def test_emailjs_template_receives_safe_rich_email_parameters(self):
        import email_verification

        with patch.multiple(
            email_verification,
            EMAILJS_SERVICE_ID="service_new",
            EMAILJS_TEMPLATE_ID="template_new",
            EMAILJS_PUBLIC_KEY="public_new",
            EMAILJS_PRIVATE_KEY="private_new",
            EMAILJS_REPLY_TO="hirondelleconjugaison@outlook.fr",
        ), patch("requests.post") as send:
            send.return_value.status_code = 200
            send.return_value.text = "OK"
            sent, error = email_verification.envoyer_email(
                "student@example.test",
                "Confirmez votre adresse e-mail",
                "Bonjour <élève>.\n\nVoici votre code.",
                code="123456",
                code_hint="Valable 15 minutes",
                preheader="Encore une étape.",
            )

        self.assertTrue(sent, error)
        payload = send.call_args.kwargs["json"]
        self.assertEqual(payload["service_id"], "service_new")
        self.assertEqual(payload["template_id"], "template_new")
        params = payload["template_params"]
        self.assertEqual(params["to_email"], "student@example.test")
        self.assertEqual(params["reply_to"], "hirondelleconjugaison@outlook.fr")
        self.assertEqual(params["code"], "123456")
        self.assertIn("&lt;élève&gt;", params["message_html"])
        self.assertIn('style="margin:0 0 16px;"', params["message_html"])
        self.assertEqual(params["cta_url"], "")
        self.assertEqual(params["unsubscribe_url"], "")
        self.assertTrue(params["is_generic"])
        self.assertFalse(params["is_signup_code"])
        self.assertFalse(params["is_streak"])

    def test_emailjs_template_selects_one_layout_for_each_email_variant(self):
        import email_verification

        with patch.multiple(
            email_verification,
            EMAILJS_SERVICE_ID="service_new",
            EMAILJS_TEMPLATE_ID="template_new",
            EMAILJS_PUBLIC_KEY="public_new",
            EMAILJS_PRIVATE_KEY="private_new",
        ), patch("requests.post") as send:
            send.return_value.status_code = 200
            send.return_value.text = "OK"

            for variant in email_verification.EMAIL_VARIANTS:
                sent, error = email_verification.envoyer_email(
                    "student@example.test",
                    "Un message",
                    "Ton message.",
                    variant=variant,
                )
                self.assertTrue(sent, error)
                params = send.call_args.kwargs["json"]["template_params"]
                active_variants = {
                    key.removeprefix("is_")
                    for key in (
                        "is_generic",
                        "is_signup_code",
                        "is_reset_code",
                        "is_welcome",
                        "is_streak",
                        "is_level",
                        "is_badge",
                        "is_security",
                    )
                    if params[key]
                }
                expected_flag = {
                    "generic": "generic",
                    "signup_code": "signup_code",
                    "reset_code": "reset_code",
                    "welcome": "welcome",
                    "streak": "streak",
                    "level": "level",
                    "badge": "badge",
                    "security": "security",
                }[variant]
                self.assertEqual(active_variants, {expected_flag})

            sent, error = email_verification.envoyer_email(
                "student@example.test",
                "Un message",
                "Ton message.",
                variant="unknown",
            )
            self.assertFalse(sent)
            self.assertIn("pas reconnu", error)
            self.assertEqual(send.call_count, len(email_verification.EMAIL_VARIANTS))

    def test_email_template_does_not_depend_on_external_images(self):
        project = Path(main.__file__).parent
        template = (project / "docs" / "emailjs-template.html").read_text(
            encoding="utf-8"
        )

        self.assertNotIn("<img", template)
        self.assertNotIn("cid:logo-email.png", template)
        self.assertIn("{{{message_html}}}", template)
        self.assertNotIn("{{#code}}", template)
        self.assertNotIn("{{else}}", template)
        self.assertNotIn(">H</span>", template)
        self.assertIn('align="center" valign="middle" bgcolor="#0f5cc8"', template)
        self.assertIn("text-align:center;", template)
        self.assertNotRegex(template, r"\b(?:tu|ton|ta|tes|toi)\b|Salut|Désabonne-toi")
        for variant in (
            "is_generic",
            "is_signup_code",
            "is_reset_code",
            "is_welcome",
            "is_streak",
            "is_level",
            "is_badge",
            "is_security",
        ):
            self.assertIn(f"{{{{#{variant}}}}}", template)

    def test_password_reset_sends_security_notice_after_success(self):
        user = User(email="security@example.test", methode_connexion="email")
        db.session.add(user)
        db.session.flush()
        code = CodeVerification(
            email=user.email,
            code="123456",
            type="reset_password",
            expire_le=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        db.session.add(code)
        db.session.commit()
        with self.client.session_transaction() as reset_session:
            reset_session["email_reset"] = user.email

        with patch(
            "email_verification.envoyer_email_mot_de_passe_modifie",
            return_value=True,
        ) as notice:
            response = self.client.post(
                "/reinitialiser-password",
                data={"code": "123456", "password": "un-nouveau-mot-de-passe"},
            )

        self.assertEqual(response.status_code, 302)
        notice.assert_called_once()
        db.session.refresh(user)
        from auth import bcrypt
        self.assertTrue(bcrypt.check_password_hash(
            user.password_hash, "un-nouveau-mot-de-passe"
        ))

    def test_account_deletion_sends_confirmation_after_data_is_removed(self):
        user = User(email="delete@example.test")
        db.session.add(user)
        db.session.commit()
        with self.client.session_transaction() as login_session:
            login_session["_user_id"] = str(user.id)
            login_session["_fresh"] = True
        g.pop("_login_user", None)

        with patch(
            "email_verification.envoyer_email_compte_supprime",
            return_value=True,
        ) as notice:
            response = self.client.post("/supprimer-compte")

        self.assertEqual(response.status_code, 302)
        notice.assert_called_once_with(user.email)
        self.assertIsNone(User.query.filter_by(email=user.email).first())

    def test_registration_requires_age_and_terms_acknowledgements(self):
        for data in (
            {"age_ok": "1"},
            {"conditions_ok": "1"},
        ):
            response = self.client.post(
                "/inscription",
                data={
                    "email": "eleve@example.test",
                    "password": "un-mot-de-passe",
                    **data,
                },
            )
            self.assertEqual(response.status_code, 302)
            self.assertIn("/inscription", response.location)

        self.assertIsNone(CodeVerification.query.filter_by(email="eleve@example.test").first())

    def test_auth_pages_show_required_legal_checks_and_links(self):
        response = self.client.get("/inscription")
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertNotIn("Un compte pour garder ton élan", page)
        self.assertIn('name="age_ok" value="1" required', page)
        self.assertIn('name="conditions_ok" value="1" required', page)
        self.assertIn('href="/conditions"', page)
        self.assertIn('href="/confidentialite"', page)
        self.assertIn('href="/mentions-legales"', page)
        self.assertIn('formaction="/inscription/oauth/google"', page)
        self.assertIn('formaction="/inscription/oauth/github"', page)

        response = self.client.get("/connexion")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Créer un compte", response.get_data(as_text=True))

    def test_oauth_registration_requires_legal_acknowledgements(self):
        response = self.client.post("/inscription/oauth/google")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/inscription", response.location)

        response = self.client.post(
            "/inscription/oauth/github",
            data={"age_ok": "1", "conditions_ok": "1"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/inscription", response.location)
        self.assertEqual(User.query.count(), 0)

    def test_quiz_feedback_includes_learning_hint(self):
        with self.client.session_transaction() as quiz_session:
            quiz_session.update({
                "mode": "entrainement",
                "score": 0,
                "total": 0,
                "erreurs": [],
                "start": time.time(),
                "bonne": "étais",
                "verbe": "être",
                "mode_verbe": "indicatif",
                "temps": "imparfait",
                "sujet": "je",
                "voix_question": "active",
            })

        response = self.client.post("/quiz", data={"reponse": "etaisent"})
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Réponse attendue", page)
        self.assertIn("À retenir", page)
        self.assertIn("à l’imparfait", page.casefold())
        with self.client.session_transaction() as quiz_session:
            self.assertEqual(len(quiz_session["erreurs"]), 1)

    def test_evaluation_hides_answer_and_learning_hint_until_results(self):
        with self.client.session_transaction() as quiz_session:
            quiz_session.update({
                "mode": "evaluation",
                "score": 0,
                "total": 0,
                "erreurs": [],
                "start": time.time(),
                "timer": 300,
                "questions_restantes": 10,
                "bonne": "étais",
                "verbe": "être",
                "mode_verbe": "indicatif",
                "temps": "imparfait",
                "sujet": "je",
                "voix_question": "active",
            })

        response = self.client.post("/quiz", data={"reponse": "etais"})
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertNotIn("Réponse attendue", page)
        self.assertNotIn("À retenir", page)
        self.assertIn('role="timer"', page)
        self.assertIn('aria-valuenow="1"', page)
        self.assertIn('aria-valuemax="10"', page)
        self.assertIn("bilan s'affiche automatiquement", page)

    def test_cleanup_requires_admin_and_post(self):
        self.assertEqual(self.client.get("/admin/nettoyer-bdd").status_code, 405)
        self.assertEqual(self.client.post("/admin/nettoyer-bdd").status_code, 302)

        now = datetime.now(timezone.utc)
        admin = User(email="admin@example.test", nom="Admin", email_verifie=True)
        db.session.add(admin)
        db.session.flush()
        old_date = now - timedelta(days=100)
        old_ticket = Ticket(
            user_id=admin.id,
            type="bug",
            sujet="ticket fermé",
            statut="fermé",
            date_creation=old_date,
        )
        old_open_ticket = Ticket(
            user_id=admin.id,
            type="suggestion",
            sujet="ticket ouvert de plus d'un an",
            statut="ouvert",
            date_creation=now - timedelta(days=400),
        )
        recent_open_ticket = Ticket(
            user_id=admin.id,
            type="bug",
            sujet="ticket récent",
            statut="ouvert",
            date_creation=now - timedelta(days=100),
        )
        expired_code = CodeVerification(
            email=admin.email,
            code="123456",
            type="inscription",
            expire_le=old_date,
            date_creation=old_date,
        )
        inactive_user = User(
            email="inactive@example.test",
            nom="Inactif",
            email_verifie=True,
            date_creation=now - timedelta(days=365 * 4),
            derniere_session=(now - timedelta(days=365 * 4)).date(),
        )
        db.session.add_all([
            old_ticket, old_open_ticket, recent_open_ticket, expired_code, inactive_user,
        ])
        db.session.commit()
        inactive_ticket = Ticket(
            user_id=inactive_user.id,
            type="bug",
            sujet="données à effacer avec le compte",
            statut="ouvert",
            date_creation=now - timedelta(days=10),
        )
        db.session.add(inactive_ticket)
        db.session.flush()
        db.session.add_all([
            MessageTicket(
                ticket_id=inactive_ticket.id,
                auteur="user",
                contenu="message associé au compte inactif",
            ),
            AgregatVerbe(
                user_id=inactive_user.id,
                verbe="être",
                mode="indicatif",
                temps="présent",
                nb_total=1,
                nb_correct=1,
            ),
            ReponseRecente(
                user_id=inactive_user.id,
                verbe="être",
                mode="indicatif",
                temps="présent",
                correct=True,
            ),
            CodeVerification(
                email=inactive_user.email,
                code="654321",
                type="reset_password",
                expire_le=now + timedelta(minutes=15),
                date_creation=now - timedelta(hours=1),
            ),
        ])
        db.session.commit()

        with self.client.session_transaction() as login_session:
            login_session["_user_id"] = str(admin.id)
            login_session["_fresh"] = True
        g.pop("_login_user", None)
        response = self.client.post("/admin/nettoyer-bdd")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "codes_supprimés": 2,
            "tickets_supprimés": 3,
            "comptes_supprimés": 1,
        })
        self.assertIsNone(User.query.filter_by(email=inactive_user.email).first())
        self.assertIsNotNone(User.query.filter_by(email=admin.email).first())
        self.assertIsNotNone(Ticket.query.filter_by(id=recent_open_ticket.id).first())
        self.assertIsNone(Ticket.query.filter_by(id=inactive_ticket.id).first())
        self.assertEqual(MessageTicket.query.count(), 0)
        self.assertEqual(AgregatVerbe.query.count(), 0)
        self.assertEqual(ReponseRecente.query.count(), 0)
        self.assertEqual(CodeVerification.query.count(), 0)

    def test_cleanup_cron_requires_bearer_token_and_skips_csrf(self):
        main.app.config["WTF_CSRF_ENABLED"] = True
        with patch.object(main, "RETENTION_CLEANUP_TOKEN", "a-long-test-token"):
            unauthenticated = self.client.post("/taches/nettoyer-bdd")
            self.assertEqual(unauthenticated.status_code, 401)

            authorized = self.client.post(
                "/taches/nettoyer-bdd",
                headers={"Authorization": "Bearer a-long-test-token"},
            )
        self.assertEqual(authorized.status_code, 200)
        self.assertEqual(authorized.get_json(), {
            "codes_supprimés": 0,
            "tickets_supprimés": 0,
            "comptes_supprimés": 0,
        })

    def test_robot_rules_block_training_bots_and_allow_citation_bots(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        robots = response.get_data(as_text=True)
        self.assertIn("User-agent: GPTBot\nDisallow: /", robots)
        self.assertIn("User-agent: Google-Extended\nDisallow: /", robots)
        self.assertIn("User-agent: OAI-SearchBot\nAllow: /", robots)
        self.assertIn("Disallow: /compte", robots)
        self.assertIn("Disallow: /admin/", robots)
        self.assertIn("Sitemap: https://hirondelleconjugaison.onrender.com/sitemap.xml", robots)

        llms = self.client.get("/llms.txt")
        self.assertEqual(llms.status_code, 200)
        llms_text = llms.get_data(as_text=True)
        self.assertIn("peuvent être explorées et citées", llms_text)
        self.assertIn("ne doit pas être utilisé pour entraîner", llms_text)

    def test_gdpr_contact_is_visible_without_account(self):
        for route in ("mentions-legales", "confidentialite"):
            response = self.client.get(f"/{route}")
            self.assertEqual(response.status_code, 200)
            page = response.get_data(as_text=True)
            self.assertIn("hirondelleconjugaison@outlook.fr", page)

    def test_homepage_uses_real_counts_and_valid_image_markup(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("543 verbes", page)
        self.assertNotIn("stats_comm", page)
        self.assertIn('alt="Hirondelle Conjugaison" id="hirondelle-img"', page)

    def test_learning_hint_handles_common_rules(self):
        self.assertIn("radical du futur", main.conseil_conjugaison("conditionnel", "présent"))
        self.assertIn("s’accorde", main.conseil_conjugaison("indicatif", "présent", "passive"))

    def test_targeted_quiz_page_explains_selection_steps(self):
        response = self.client.get("/cible")
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Étape 1", page)
        self.assertIn("Ta sélection", page)
        self.assertIn("Pour commencer rapidement", page)
        self.assertIn("verb-filter", page)

    def test_targeted_quiz_rejects_empty_selection(self):
        response = self.client.post("/cible_start", data={})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/cible")

    def test_unknown_route_renders_custom_not_found_page(self):
        response = self.client.get("/page-inconnue-pour-test")
        self.assertEqual(response.status_code, 404)
        self.assertIn("Oups, cette page a pris son envol", response.get_data(as_text=True))

    def test_targeted_quiz_with_both_voices_uses_only_available_voice(self):
        response = self.client.post(
            "/cible_start",
            data={
                "modes": ["indicatif"],
                "temps": ["indicatif|présent"],
                "personnes": ["1s"],
                "voix": ["actif", "passif"],
                "verbes": ["aller"],
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/quiz")

        response = self.client.get("/quiz")
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            self.assertEqual(session["voix_question"], "active")
            self.assertEqual(session["verbe"], "aller")

    def test_legal_pages_are_routed_and_include_responsive_table_support(self):
        for path in ("/conditions", "/confidentialite", "/mentions-legales"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn('class="legal"', response.get_data(as_text=True))
        privacy = self.client.get("/confidentialite").get_data(as_text=True)
        self.assertIn("<table>", privacy)
        self.assertIn("overflow-x:auto", privacy)

    def test_leaderboard_only_shows_opted_in_players_and_no_emails(self):
        opted_in = User(email="visible@example.test", nom="Élève", classement_public=True, xp_total=25)
        private = User(email="private@example.test", nom="Privé", classement_public=False, xp_total=1000)
        db.session.add_all([opted_in, private])
        db.session.commit()

        response = self.client.get("/classement")
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Élève", page)
        self.assertNotIn("Privé", page)
        self.assertNotIn("visible@example.test", page)
        self.assertNotIn("private@example.test", page)

    def test_account_preferences_and_export_work(self):
        user = User(email="account@example.test", nom="Compte test")
        db.session.add(user)
        db.session.commit()
        with self.client.session_transaction() as login_session:
            login_session["_user_id"] = str(user.id)
            login_session["_fresh"] = True

        response = self.client.post("/compte/preferences", data={"classement": "on"})
        self.assertEqual(response.status_code, 302)
        db.session.refresh(user)
        self.assertTrue(user.classement_public)
        self.assertFalse(user.rappels_email)

        response = self.client.get("/compte/export")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment;", response.headers["Content-Disposition"])
        export = response.get_json()
        self.assertEqual(export["compte"]["email"], user.email)
        self.assertNotIn("password_hash", export["compte"])

    def test_answer_normalization_accepts_missing_accents_and_case(self):
        self.assertEqual(main.normaliser_reponse(" ÉTAIS "), main.normaliser_reponse("etais"))

    def test_session_results_show_charts_and_use_informal_tone(self):
        with self.client.session_transaction() as quiz_session:
            quiz_session.update({
                "mode": "evaluation",
                "start": time.time(),
                "total": 2,
                "score": 1,
                "erreurs": [{
                    "verbe": "être", "mode": "indicatif", "temps": "imparfait",
                    "personne": "je", "voix": "active", "attendu": "étais", "donne": "étaient",
                }],
            })

        response = self.client.get("/fin")
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Évaluation terminée", page)
        self.assertIn("analysis-charts", page)
        self.assertIn("tes résultats", page)
        self.assertIn("Créer un quiz ciblé", page)

    def test_unsubscribe_requires_confirmation_then_disables_reminders(self):
        user = User(email="unsubscribe@example.test")
        db.session.add(user)
        db.session.commit()
        from rappels import token_desabonnement

        url = f"/desabonnement/{token_desabonnement(user.id)}"
        self.assertIn("Me désabonner", self.client.get(url).get_data(as_text=True))
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        db.session.refresh(user)
        self.assertFalse(user.rappels_email)
        self.assertIn("Tu ne recevras plus de rappels", response.get_data(as_text=True))

    def test_password_reset_code_can_be_resent_from_verification_page(self):
        user = User(email="reset@example.test", methode_connexion="email")
        db.session.add(user)
        db.session.commit()
        with self.client.session_transaction() as reset_session:
            reset_session["email_reset"] = user.email

        with patch("email_verification.envoyer_email", return_value=(True, None)):
            response = self.client.post("/renvoyer-code-reset", data={})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/reinitialiser-password")
        self.assertIsNotNone(CodeVerification.query.filter_by(
            email=user.email, type="reset_password", utilise=False
        ).first())

    def test_perfect_evaluation_unlocks_its_badge(self):
        user = User(email="perfect@example.test", email_verifie=True)
        db.session.add(user)
        db.session.commit()
        with self.client.session_transaction() as login_session:
            login_session["_user_id"] = str(user.id)
            login_session["_fresh"] = True
            login_session.update({
                "mode": "evaluation", "score": 0, "total": 0, "erreurs": [],
                "start": time.time(), "timer": 300, "questions_restantes": 10,
                "bonne": "étais", "verbe": "être", "mode_verbe": "indicatif",
                "temps": "imparfait", "sujet": "je", "voix_question": "active",
            })

        for _ in range(10):
            with self.client.session_transaction() as quiz_session:
                quiz_session.update({
                    "bonne": "étais", "verbe": "être", "mode_verbe": "indicatif",
                    "temps": "imparfait", "sujet": "je", "voix_question": "active",
                })
            response = self.client.post("/quiz", data={"reponse": "étais"})

        self.assertEqual(response.status_code, 302)
        db.session.refresh(user)
        self.assertIn("note_parfaite", user.liste_badges())


if __name__ == "__main__":
    unittest.main()
