"""Regression tests for Session and CSRF cookie attributes."""

from django.conf import settings
from rest_framework import status
from rest_framework.test import APIClient

from .test_auth_api import AuthApiTestBase


class CookieSecurityTests(AuthApiTestBase):
    @staticmethod
    def morsel(response, name):
        assert name in response.cookies
        return response.cookies[name]

    def assert_csrf_cookie_policy(self, morsel):
        self.assertTrue(morsel["httponly"])
        self.assertEqual(morsel["samesite"], "Lax")
        self.assertEqual(morsel["path"], "/")
        self.assertEqual(
            bool(morsel["secure"]), settings.CSRF_COOKIE_SECURE
        )

    def assert_session_cookie_policy(self, morsel):
        self.assertTrue(morsel["httponly"])
        self.assertEqual(morsel["samesite"], "Lax")
        self.assertEqual(morsel["path"], "/")
        self.assertEqual(
            bool(morsel["secure"]), settings.SESSION_COOKIE_SECURE
        )
        self.assertFalse(morsel["expires"])
        self.assertFalse(morsel["max-age"])

    def test_anonymous_csrf_endpoint_cookie_attributes(self):
        client = APIClient(enforce_csrf_checks=True)
        response = client.get(self.csrf_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/json")

        morsel = self.morsel(response, settings.CSRF_COOKIE_NAME)
        self.assertTrue(morsel.value)
        self.assert_csrf_cookie_policy(morsel)

        token = response.json()["csrfToken"]
        self.assertIsInstance(token, str)
        self.assertTrue(token)

        login_response = client.post(
            self.login_url,
            {
                "username": "test_ot1",
                "password": self.passwords["test_ot1"],
            },
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(
            login_response.status_code, status.HTTP_200_OK
        )

    def test_login_response_session_and_csrf_cookie_attributes(self):
        client = APIClient(enforce_csrf_checks=True)
        old_csrf_cookie = None
        csrf_response = client.get(self.csrf_url)
        old_csrf_cookie = self.morsel(
            csrf_response, settings.CSRF_COOKIE_NAME
        ).value

        login_response = client.post(
            self.login_url,
            {
                "username": "test_ot1",
                "password": self.passwords["test_ot1"],
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_response.json()["csrfToken"],
        )
        self.assertEqual(
            login_response.status_code, status.HTTP_200_OK
        )

        session_morsel = self.morsel(
            login_response, settings.SESSION_COOKIE_NAME
        )
        self.assertTrue(session_morsel.value)
        self.assert_session_cookie_policy(session_morsel)

        csrf_morsel = self.morsel(
            login_response, settings.CSRF_COOKIE_NAME
        )
        self.assertTrue(csrf_morsel.value)
        self.assertNotEqual(csrf_morsel.value, old_csrf_cookie)
        self.assert_csrf_cookie_policy(csrf_morsel)

        logout_response = client.post(
            self.logout_url,
            {},
            format="json",
            HTTP_X_CSRFTOKEN=login_response.json()["csrfToken"],
        )
        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )

    def test_authenticated_me_response_session_cookie_attributes(self):
        client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(client, "test_ot1")
        self.assertEqual(
            login_response.status_code, status.HTTP_200_OK
        )

        me_response = client.get(self.me_url)
        self.assertEqual(me_response.status_code, status.HTTP_200_OK)

        session_morsel = self.morsel(
            me_response, settings.SESSION_COOKIE_NAME
        )
        self.assertTrue(session_morsel.value)
        self.assert_session_cookie_policy(session_morsel)

    def test_logout_deletes_session_cookie(self):
        client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(client, "test_ot1")
        self.assertEqual(
            login_response.status_code, status.HTTP_200_OK
        )

        logout_response = client.post(
            self.logout_url,
            {},
            format="json",
            HTTP_X_CSRFTOKEN=login_response.json()["csrfToken"],
        )

        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )
        deletion = self.morsel(
            logout_response, settings.SESSION_COOKIE_NAME
        )
        self.assertEqual(deletion.value, "")
        self.assertEqual(str(deletion["max-age"]), "0")

        me_response = client.get(self.me_url)
        self.assertEqual(me_response.status_code, status.HTTP_403_FORBIDDEN)
