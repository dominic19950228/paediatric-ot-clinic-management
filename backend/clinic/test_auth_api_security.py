"""Security regression tests for the session-based authentication API."""

from django.conf import settings
from rest_framework import status
from rest_framework.test import APIClient

from .test_auth_api import AuthApiTestBase


class LoginCsrfProtectionTests(AuthApiTestBase):
    def setUp(self):
        super().setUp()
        self.client = APIClient(enforce_csrf_checks=True)
        self.payload = {
            "username": "test_ot1",
            "password": self.passwords["test_ot1"],
        }

    def test_missing_csrf_header_returns_json_403(self):
        self.csrf_token(self.client)

        response = self.client.post(
            self.login_url, self.payload, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            response.json(), {"detail": "CSRF verification failed."}
        )
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_invalid_csrf_token_returns_403(self):
        self.csrf_token(self.client)

        response = self.client.post(
            self.login_url,
            self.payload,
            format="json",
            HTTP_X_CSRFTOKEN="invalid-csrf-token",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_missing_csrf_cookie_returns_403(self):
        token = self.csrf_token(self.client)
        del self.client.cookies["csrftoken"]

        response = self.client.post(
            self.login_url,
            self.payload,
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_untrusted_origin_returns_403(self):
        token = self.csrf_token(self.client)

        response = self.client.post(
            self.login_url,
            self.payload,
            format="json",
            HTTP_X_CSRFTOKEN=token,
            HTTP_ORIGIN="https://untrusted.example.com",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_https_untrusted_referer_without_origin_returns_403(self):
        token = self.csrf_token(self.client)

        response = self.client.post(
            self.login_url,
            self.payload,
            format="json",
            secure=True,
            HTTP_X_CSRFTOKEN=token,
            HTTP_REFERER="https://untrusted.example.com/dashboard",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_authenticated_client_still_requires_csrf_for_login(self):
        login_response = self.login_ok(self.client, "test_ot1")
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)

        response = self.client.post(
            self.login_url, self.payload, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class CsrfRotationTests(AuthApiTestBase):
    def test_login_rotates_csrf_cookie_secret(self):
        client = APIClient(enforce_csrf_checks=True)
        csrf_response = client.get(self.csrf_url)
        self.assertEqual(csrf_response.status_code, status.HTTP_200_OK)
        old_cookie = client.cookies["csrftoken"].value
        old_token = csrf_response.json()["csrfToken"]
        self.assertTrue(old_token)

        login_response = client.post(
            self.login_url,
            {
                "username": "test_ot1",
                "password": self.passwords["test_ot1"],
            },
            format="json",
            HTTP_X_CSRFTOKEN=old_token,
        )
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)

        new_cookie = login_response.cookies["csrftoken"].value
        self.assertNotEqual(old_cookie, new_cookie)
        self.assertTrue(login_response.json()["csrfToken"])

        stale_logout = client.post(
            self.logout_url,
            {},
            format="json",
            HTTP_X_CSRFTOKEN=old_token,
        )
        self.assertEqual(
            stale_logout.status_code, status.HTTP_403_FORBIDDEN
        )

        fresh_logout = client.post(
            self.logout_url,
            {},
            format="json",
            HTTP_X_CSRFTOKEN=login_response.json()["csrfToken"],
        )
        self.assertEqual(
            fresh_logout.status_code, status.HTTP_204_NO_CONTENT
        )


class SessionSecurityTests(AuthApiTestBase):
    def test_login_rotates_anonymous_session_key(self):
        client = APIClient(enforce_csrf_checks=True)
        anonymous_key = client.session.session_key
        self.assertIsNotNone(anonymous_key)

        self.login_ok(client, "test_ot1")

        authenticated_key = client.session.session_key
        self.assertIsNotNone(authenticated_key)
        self.assertNotEqual(anonymous_key, authenticated_key)

        restored = APIClient(enforce_csrf_checks=True)
        restored.cookies[settings.SESSION_COOKIE_NAME] = anonymous_key
        response = restored.get(self.me_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_logged_out_session_cannot_be_reused(self):
        client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(client, "test_ot1")
        authenticated_key = client.session.session_key

        self.logout(client, login_response.json()["csrfToken"])
        self.assertEqual(
            client.get(self.me_url).status_code, status.HTTP_403_FORBIDDEN
        )

        restored = APIClient(enforce_csrf_checks=True)
        restored.cookies[settings.SESSION_COOKIE_NAME] = authenticated_key
        response = restored.get(self.me_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_two_clients_same_account_have_independent_sessions(self):
        client_a = APIClient(enforce_csrf_checks=True)
        client_b = APIClient(enforce_csrf_checks=True)
        login_a = self.login_ok(client_a, "test_ot1")
        self.login_ok(client_b, "test_ot1")

        key_a = client_a.session.session_key
        key_b = client_b.session.session_key
        self.assertIsNotNone(key_a)
        self.assertIsNotNone(key_b)
        self.assertNotEqual(key_a, key_b)

        self.logout(client_a, login_a.json()["csrfToken"])

        self.assertEqual(
            client_a.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            client_b.get(self.me_url).status_code, status.HTTP_200_OK
        )


class LogoutCsrfProtectionTests(AuthApiTestBase):
    def setUp(self):
        super().setUp()
        self.client = APIClient(enforce_csrf_checks=True)
        self.login_response = self.login_ok(self.client, "test_ot1")

    def test_missing_csrf_token_returns_403_and_stays_authenticated(self):
        response = self.client.post(self.logout_url, {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(self.me_url).status_code, status.HTTP_200_OK
        )

    def test_invalid_csrf_token_returns_403_and_stays_authenticated(self):
        response = self.client.post(
            self.logout_url,
            {},
            format="json",
            HTTP_X_CSRFTOKEN="invalid-csrf-token",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(self.me_url).status_code, status.HTTP_200_OK
        )


class ResponseSecurityTests(AuthApiTestBase):
    def assert_no_store(self, response):
        self.assertIn("no-store", response.get("Cache-Control", ""))

    def test_cache_control_no_store_on_all_response_types(self):
        client = APIClient(enforce_csrf_checks=True)

        responses = [client.get(self.csrf_url)]
        self.assert_no_store(responses[-1])

        login_response = client.post(
            self.login_url,
            {
                "username": "test_ot1",
                "password": self.passwords["test_ot1"],
            },
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(client),
        )
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        self.assert_no_store(login_response)

        self.assert_no_store(client.get(self.me_url))

        bad_login = client.post(
            self.login_url,
            {
                "username": "test_ot1",
                "password": "wrong-password",
            },
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(client),
        )
        self.assertEqual(
            bad_login.status_code, status.HTTP_401_UNAUTHORIZED
        )
        self.assert_no_store(bad_login)

        invalid_login = client.post(
            self.login_url,
            {"username": "test_ot1"},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(client),
        )
        self.assertEqual(
            invalid_login.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assert_no_store(invalid_login)

        anonymous = APIClient(enforce_csrf_checks=True)
        anonymous_me = anonymous.get(self.me_url)
        self.assertEqual(
            anonymous_me.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assert_no_store(anonymous_me)

        csrf_rejected = APIClient(enforce_csrf_checks=True)
        csrf_rejected_me = csrf_rejected.post(
            self.login_url,
            {
                "username": "test_ot1",
                "password": "x",
            },
            format="json",
        )
        self.assertEqual(
            csrf_rejected_me.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assert_no_store(csrf_rejected_me)

        logout_response = self.logout(
            client, login_response.json()["csrfToken"]
        )
        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )
        self.assert_no_store(logout_response)

        rejected_logout = client.post(self.logout_url, {}, format="json")
        self.assertEqual(
            rejected_logout.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assert_no_store(rejected_logout)

    def test_responses_do_not_expose_credentials_or_session_keys(self):
        client = APIClient(enforce_csrf_checks=True)
        password = self.passwords["test_ot1"]
        login_response = self.login(client, "test_ot1", password)
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)

        session_key = client.session.session_key
        password_hash = self.ot1.password

        me_response = client.get(self.me_url)
        profiles = [login_response.json()["user"], me_response.json()]
        bodies = [login_response.content, me_response.content]
        for profile, body in zip(profiles, bodies):
            rendered = body.decode("utf-8")
            self.assertNotIn(password, rendered)
            self.assertNotIn(password_hash, rendered)
            self.assertNotIn(session_key, rendered)
            self.assertNotIn("password", profile)

    def assert_body_excludes_secrets(self, response, *secrets_to_check):
        rendered = response.content.decode("utf-8")
        for secret in secrets_to_check:
            self.assertNotIn(secret, rendered)

    def test_rejected_responses_do_not_expose_credentials(self):
        password_hash = self.ot1.password
        submitted_password = self.generate_password()

        invalid_credentials_client = APIClient(enforce_csrf_checks=True)
        invalid_credentials = invalid_credentials_client.post(
            self.login_url,
            {"username": "test_ot1", "password": submitted_password},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(invalid_credentials_client),
        )
        self.assertEqual(
            invalid_credentials.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assert_body_excludes_secrets(
            invalid_credentials, submitted_password, password_hash
        )

        invalid_payload_client = APIClient(enforce_csrf_checks=True)
        invalid_payload = invalid_payload_client.post(
            self.login_url,
            {"username": 123, "password": submitted_password},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(invalid_payload_client),
        )
        self.assertEqual(
            invalid_payload.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assert_body_excludes_secrets(
            invalid_payload, submitted_password, password_hash
        )

        csrf_rejected_client = APIClient(enforce_csrf_checks=True)
        csrf_rejected_login = csrf_rejected_client.post(
            self.login_url,
            {"username": "test_ot1", "password": submitted_password},
            format="json",
        )
        self.assertEqual(
            csrf_rejected_login.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assert_body_excludes_secrets(
            csrf_rejected_login, submitted_password, password_hash
        )

        logout_client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(logout_client, "test_ot1")
        session_key = logout_client.session.session_key
        csrf_rejected_logout = logout_client.post(
            self.logout_url,
            {"username": "test_ot1", "password": submitted_password},
            format="json",
        )
        self.assertEqual(
            csrf_rejected_logout.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assert_body_excludes_secrets(
            csrf_rejected_logout,
            submitted_password,
            password_hash,
            session_key,
            login_response.json()["csrfToken"],
        )

    def test_html_only_accept_returns_406(self):
        client = APIClient(enforce_csrf_checks=True)
        self.login_ok(client, "test_ot1")

        me_response = client.get(
            self.me_url, HTTP_ACCEPT="text/html"
        )
        self.assertEqual(
            me_response.status_code, status.HTTP_406_NOT_ACCEPTABLE
        )

        csrf_response = client.get(
            self.csrf_url, HTTP_ACCEPT="text/html"
        )
        self.assertEqual(
            csrf_response.status_code, status.HTTP_406_NOT_ACCEPTABLE
        )

        login_response = client.post(
            self.login_url,
            {"username": "test_ot1", "password": "x"},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(client),
            HTTP_ACCEPT="text/html",
        )
        self.assertEqual(
            login_response.status_code, status.HTTP_406_NOT_ACCEPTABLE
        )

        logout_response = client.post(
            self.logout_url,
            {},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(client),
            HTTP_ACCEPT="text/html",
        )
        self.assertEqual(
            logout_response.status_code, status.HTTP_406_NOT_ACCEPTABLE
        )
        self.assertEqual(
            client.get(self.me_url).status_code, status.HTTP_200_OK
        )

    def test_json_content_type_except_204(self):
        client = APIClient(enforce_csrf_checks=True)

        csrf_response = client.get(self.csrf_url)
        self.assertEqual(
            csrf_response["Content-Type"], "application/json"
        )

        login_response = self.login_ok(client, "test_ot1")
        self.assertEqual(
            login_response["Content-Type"], "application/json"
        )

        me_response = client.get(self.me_url)
        self.assertEqual(me_response["Content-Type"], "application/json")

        invalid_payload = client.post(
            self.login_url,
            {"username": "test_ot1"},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(client),
        )
        self.assertEqual(
            invalid_payload.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(
            invalid_payload["Content-Type"], "application/json"
        )

        invalid_credentials = client.post(
            self.login_url,
            {"username": "test_ot1", "password": "wrong-password"},
            format="json",
            HTTP_X_CSRFTOKEN=self.csrf_token(client),
        )
        self.assertEqual(
            invalid_credentials.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            invalid_credentials["Content-Type"], "application/json"
        )

        csrf_rejected_login = APIClient(enforce_csrf_checks=True).post(
            self.login_url,
            {"username": "test_ot1", "password": "x"},
            format="json",
        )
        self.assertEqual(
            csrf_rejected_login.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            csrf_rejected_login["Content-Type"], "application/json"
        )

        anonymous_me = APIClient(enforce_csrf_checks=True).get(self.me_url)
        self.assertEqual(
            anonymous_me.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(anonymous_me["Content-Type"], "application/json")

        csrf_rejected_logout = client.post(
            self.logout_url, {}, format="json"
        )
        self.assertEqual(
            csrf_rejected_logout.status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            csrf_rejected_logout["Content-Type"], "application/json"
        )

        html_accept = client.get(
            self.me_url, HTTP_ACCEPT="text/html"
        )
        self.assertEqual(
            html_accept.status_code, status.HTTP_406_NOT_ACCEPTABLE
        )
        self.assertEqual(html_accept["Content-Type"], "application/json")

        logout_response = self.logout(
            client, login_response.json()["csrfToken"]
        )
        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )
        self.assertNotIn("application/json", logout_response.get("Content-Type", ""))
