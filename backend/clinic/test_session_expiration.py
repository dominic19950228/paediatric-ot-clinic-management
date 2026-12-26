"""Regression tests for the 30-minute sliding session expiration policy."""

from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.sessions.models import Session
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from .test_auth_api import AuthApiTestBase

SESSION_LIFETIME = timedelta(seconds=1800)


class SessionExpirationTests(AuthApiTestBase):
    @staticmethod
    def session_expire_date(session_key):
        return Session.objects.get(session_key=session_key).expire_date

    def test_session_configuration_policy(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 1800)
        self.assertIs(settings.SESSION_SAVE_EVERY_REQUEST, True)
        self.assertIs(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE, True)

    def test_login_creates_session_expiring_after_1800_seconds(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            login_response = self.login_ok(client, "test_ot1")
            self.assertEqual(
                login_response.status_code, status.HTTP_200_OK
            )

            session_key = client.session.session_key
            self.assertIsNotNone(session_key)
            self.assertTrue(
                Session.objects.filter(session_key=session_key).exists()
            )
            self.assertEqual(
                self.session_expire_date(session_key),
                start + SESSION_LIFETIME,
            )

    def test_session_remains_valid_before_expiry_boundary(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client, "test_ot1")

            clock.return_value = start + timedelta(seconds=1799)
            response = client.get(self.me_url)

            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assert_profile(response.json(), "test_ot1")

    def test_session_expires_at_exact_boundary(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client, "test_ot1")

            clock.return_value = start + SESSION_LIFETIME
            response = client.get(self.me_url)

            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_session_expires_after_boundary(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client, "test_ot1")

            clock.return_value = start + SESSION_LIFETIME + timedelta(
                seconds=1
            )
            response = client.get(self.me_url)

            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_session_expiration_slides_with_activity(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client, "test_ot1")
            session_key = client.session.session_key
            self.assertEqual(
                self.session_expire_date(session_key),
                start + SESSION_LIFETIME,
            )

            clock.return_value = start + timedelta(seconds=1200)
            response = client.get(self.me_url)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(
                self.session_expire_date(session_key),
                start + timedelta(seconds=3000),
            )

            clock.return_value = start + timedelta(seconds=3000)
            response = client.get(self.me_url)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_each_request_extends_expiration_from_latest_activity(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client, "test_ot1")
            session_key = client.session.session_key

            for offset, expected_expiry in (
                (1200, 3000),
                (2400, 4200),
                (3600, 5400),
            ):
                clock.return_value = start + timedelta(seconds=offset)
                with self.subTest(offset=offset):
                    response = client.get(self.me_url)
                    self.assertEqual(
                        response.status_code, status.HTTP_200_OK
                    )
                    self.assertEqual(
                        self.session_expire_date(session_key),
                        start + timedelta(seconds=expected_expiry),
                    )

    def test_expired_session_cannot_be_replayed(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client, "test_ot1")
            expired_key = client.session.session_key

            clock.return_value = start + SESSION_LIFETIME + timedelta(
                seconds=1
            )
            response = client.get(self.me_url)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

            restored = APIClient(enforce_csrf_checks=True)
            restored.cookies[settings.SESSION_COOKIE_NAME] = expired_key
            replay = restored.get(self.me_url)
            self.assertEqual(replay.status_code, status.HTTP_403_FORBIDDEN)

    def test_relogin_after_expiration_gets_fresh_session(self):
        client = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client, "test_ot1")
            old_key = client.session.session_key

            clock.return_value = start + SESSION_LIFETIME + timedelta(
                seconds=1
            )
            expired_response = client.get(self.me_url)
            self.assertEqual(
                expired_response.status_code, status.HTTP_403_FORBIDDEN
            )

            login_response = self.login_ok(client, "test_ot1")
            self.assertEqual(
                login_response.status_code, status.HTTP_200_OK
            )

            new_key = client.session.session_key
            self.assertIsNotNone(new_key)
            self.assertNotEqual(new_key, old_key)
            self.assertEqual(
                self.session_expire_date(new_key),
                clock.return_value + SESSION_LIFETIME,
            )

            me_response = client.get(self.me_url)
            self.assertEqual(me_response.status_code, status.HTTP_200_OK)
            self.assert_profile(me_response.json(), "test_ot1")

    def test_sessions_expire_independently(self):
        client_a = APIClient(enforce_csrf_checks=True)
        client_b = APIClient(enforce_csrf_checks=True)
        start = timezone.now()

        with patch(
            "django.utils.timezone.now", return_value=start
        ) as clock:
            self.login_ok(client_a, "test_ot1")
            self.login_ok(client_b, "test_ot2")

            key_a = client_a.session.session_key
            key_b = client_b.session.session_key
            self.assertNotEqual(key_a, key_b)
            self.assertEqual(
                self.session_expire_date(key_a), start + SESSION_LIFETIME
            )
            self.assertEqual(
                self.session_expire_date(key_b), start + SESSION_LIFETIME
            )

            clock.return_value = start + timedelta(seconds=1200)
            response_a = client_a.get(self.me_url)
            self.assertEqual(response_a.status_code, status.HTTP_200_OK)
            self.assertEqual(
                self.session_expire_date(key_a),
                start + timedelta(seconds=3000),
            )
            self.assertEqual(
                self.session_expire_date(key_b), start + SESSION_LIFETIME
            )

            clock.return_value = start + timedelta(seconds=2100)
            response_a = client_a.get(self.me_url)
            self.assertEqual(response_a.status_code, status.HTTP_200_OK)
            self.assert_profile(response_a.json(), "test_ot1")

            response_b = client_b.get(self.me_url)
            self.assertEqual(
                response_b.status_code, status.HTTP_403_FORBIDDEN
            )
