"""Functional tests for the session-based authentication API."""

import secrets
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from .models import Therapist
from .roles import Role

FAST_PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

PROFILE_FIELDS = {
    "id",
    "username",
    "first_name",
    "last_name",
    "roles",
    "therapist_code",
    "effective_role",
}


@override_settings(PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class AuthApiTestBase(APITestCase):
    """Shared synthetic accounts and CSRF-aware request helpers."""

    @staticmethod
    def generate_password():
        return secrets.token_urlsafe(32)

    @classmethod
    def setUpTestData(cls):
        call_command("setup_roles", stdout=StringIO(), stderr=StringIO())

        user_model = get_user_model()
        cls.passwords = {
            username: cls.generate_password()
            for username in (
                "test_owner",
                "test_receptionist",
                "test_ot1",
                "test_ot2",
                "test_inactive",
                "test_no_roles",
                "test_multi",
            )
        }

        def make_user(username, **kwargs):
            return user_model.objects.create_user(
                username=username,
                password=cls.passwords[username],
                **kwargs,
            )

        owner_group = Group.objects.get(name=Role.OWNER.value)
        receptionist_group = Group.objects.get(name=Role.RECEPTIONIST.value)
        ot_group = Group.objects.get(name=Role.OT.value)
        auditor_group = Group.objects.create(name="Auditors")

        cls.owner = make_user(
            "test_owner",
            first_name="Test",
            last_name="Owner",
        )
        cls.owner.groups.add(owner_group)

        cls.receptionist = make_user(
            "test_receptionist",
            first_name="Test",
            last_name="Receptionist",
        )
        cls.receptionist.groups.add(receptionist_group)

        cls.ot1 = make_user(
            "test_ot1",
            first_name="Test",
            last_name="Therapist One",
        )
        cls.ot1.groups.add(ot_group)
        cls.therapist_ot1 = Therapist.objects.create(
            code="OT1", user=cls.ot1
        )

        cls.ot2 = make_user(
            "test_ot2",
            first_name="Test",
            last_name="Therapist Two",
        )
        cls.ot2.groups.add(ot_group)
        cls.therapist_ot2 = Therapist.objects.create(
            code="OT2", user=cls.ot2
        )

        cls.inactive = make_user(
            "test_inactive",
            first_name="Test",
            last_name="Inactive",
            is_active=False,
        )
        cls.inactive.groups.add(ot_group)

        cls.no_roles = make_user(
            "test_no_roles",
            first_name="Test",
            last_name="No Roles",
        )

        cls.multi = make_user(
            "test_multi",
            first_name="Test",
            last_name="Multi Role",
        )
        cls.multi.groups.add(owner_group, ot_group, auditor_group)

        cls.expected_profiles = {
            cls.owner.username: {
                "id": cls.owner.pk,
                "username": cls.owner.username,
                "first_name": "Test",
                "last_name": "Owner",
                "roles": [Role.OWNER.value],
                "therapist_code": None,
                "effective_role": Role.OWNER.value,
            },
            cls.receptionist.username: {
                "id": cls.receptionist.pk,
                "username": cls.receptionist.username,
                "first_name": "Test",
                "last_name": "Receptionist",
                "roles": [Role.RECEPTIONIST.value],
                "therapist_code": None,
                "effective_role": Role.RECEPTIONIST.value,
            },
            cls.ot1.username: {
                "id": cls.ot1.pk,
                "username": cls.ot1.username,
                "first_name": "Test",
                "last_name": "Therapist One",
                "roles": [Role.OT.value],
                "therapist_code": "OT1",
                "effective_role": Role.OT.value,
            },
            cls.ot2.username: {
                "id": cls.ot2.pk,
                "username": cls.ot2.username,
                "first_name": "Test",
                "last_name": "Therapist Two",
                "roles": [Role.OT.value],
                "therapist_code": "OT2",
                "effective_role": Role.OT.value,
            },
            cls.no_roles.username: {
                "id": cls.no_roles.pk,
                "username": cls.no_roles.username,
                "first_name": "Test",
                "last_name": "No Roles",
                "roles": [],
                "therapist_code": None,
                "effective_role": None,
            },
            cls.multi.username: {
                "id": cls.multi.pk,
                "username": cls.multi.username,
                "first_name": "Test",
                "last_name": "Multi Role",
                "roles": sorted([Role.OWNER.value, Role.OT.value]),
                "therapist_code": None,
                "effective_role": None,
            },
        }

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.csrf_url = reverse("clinic_api:auth-csrf")
        self.login_url = reverse("clinic_api:auth-login")
        self.me_url = reverse("clinic_api:auth-me")
        self.logout_url = reverse("clinic_api:auth-logout")

    def csrf_token(self, client):
        response = client.get(self.csrf_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        token = response.json()["csrfToken"]
        self.assertIsInstance(token, str)
        self.assertTrue(token)
        return token

    def login(self, client, username, password):
        token = self.csrf_token(client)
        return client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )

    def login_ok(self, client, username):
        response = self.login(
            client, username, self.passwords[username]
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response

    def logout(self, client, csrf_token):
        return client.post(
            self.logout_url, {}, format="json", HTTP_X_CSRFTOKEN=csrf_token
        )

    def assert_profile(self, payload, username):
        self.assertEqual(set(payload), PROFILE_FIELDS)
        self.assertEqual(payload, self.expected_profiles[username])


class CsrfEndpointTests(AuthApiTestBase):
    def test_anonymous_get_returns_json_with_token_and_cookie(self):
        response = self.client.get(self.csrf_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(set(response.json()), {"csrfToken"})
        token = response.json()["csrfToken"]
        self.assertIsInstance(token, str)
        self.assertTrue(token)
        self.assertIn("csrftoken", response.cookies)

    def test_repeated_token_retrieval_remains_functional(self):
        first = self.client.get(self.csrf_url)
        second = self.client.get(self.csrf_url)

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertTrue(first.json()["csrfToken"])
        self.assertTrue(second.json()["csrfToken"])

    def test_post_is_not_supported(self):
        response = self.client.post(self.csrf_url)

        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )


class LoginSuccessTests(AuthApiTestBase):
    def test_all_account_types_can_log_in_with_expected_profiles(self):
        for username in self.expected_profiles:
            with self.subTest(username=username):
                client = APIClient(enforce_csrf_checks=True)
                response = self.login_ok(client, username)

                self.assertEqual(
                    set(response.json()), {"user", "csrfToken"}
                )
                self.assert_profile(response.json()["user"], username)
                self.assertIsInstance(response.json()["csrfToken"], str)
                self.assertTrue(response.json()["csrfToken"])

    def test_login_establishes_session_and_returns_usable_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        response = self.login_ok(client, "test_ot1")

        self.assertEqual(
            client.session.get("_auth_user_id"), str(self.ot1.pk)
        )

        logout_response = self.logout(
            client, response.json()["csrfToken"]
        )
        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )

    def test_login_preserves_existing_group_memberships(self):
        client = APIClient(enforce_csrf_checks=True)
        self.login_ok(client, "test_multi")

        self.multi.refresh_from_db()
        group_names = set(
            self.multi.groups.values_list("name", flat=True)
        )
        self.assertEqual(
            group_names, {Role.OWNER.value, Role.OT.value, "Auditors"}
        )


class LoginFailureTests(AuthApiTestBase):
    INVALID_CREDENTIALS = {
        "incorrect_password": ("test_ot1", "definitely-wrong-password"),
        "unknown_username": ("no_such_user", "any-password"),
        "inactive_account": ("test_inactive", None),
    }

    def test_invalid_credentials_return_generic_401(self):
        for scenario, (username, password) in self.INVALID_CREDENTIALS.items():
            with self.subTest(scenario=scenario):
                client = APIClient(enforce_csrf_checks=True)
                actual_password = (
                    self.passwords[username]
                    if password is None
                    else password
                )
                response = self.login(client, username, actual_password)

                self.assertEqual(
                    response.status_code,
                    status.HTTP_401_UNAUTHORIZED,
                )
                self.assertEqual(
                    response.json(),
                    {"detail": "Invalid username or password."},
                )

    def test_missing_or_empty_fields_return_400(self):
        client = APIClient(enforce_csrf_checks=True)
        token = self.csrf_token(client)
        payloads = [
            {"password": "x"},
            {"username": "test_ot1"},
            {"username": "", "password": "x"},
            {"username": "test_ot1", "password": ""},
            {},
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                response = client.post(
                    self.login_url,
                    payload,
                    format="json",
                    HTTP_X_CSRFTOKEN=token,
                )
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )

    def test_invalid_field_types_return_400(self):
        client = APIClient(enforce_csrf_checks=True)
        token = self.csrf_token(client)
        payloads = [
            {"username": 123, "password": "x"},
            {"username": "test_ot1", "password": 123},
            {"username": ["test_ot1"], "password": "x"},
            {"username": "test_ot1", "password": ["x"]},
            {"username": True, "password": "x"},
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                response = client.post(
                    self.login_url,
                    payload,
                    format="json",
                    HTTP_X_CSRFTOKEN=token,
                )
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )

    def test_unexpected_privilege_fields_return_400(self):
        client = APIClient(enforce_csrf_checks=True)
        token = self.csrf_token(client)
        payloads = [
            {
                "username": "test_ot1",
                "password": "x",
                "is_superuser": True,
            },
            {
                "username": "test_ot1",
                "password": "x",
                "role": "Owner",
            },
            {
                "username": "test_ot1",
                "password": "x",
                "groups": ["Owner"],
            },
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                response = client.post(
                    self.login_url,
                    payload,
                    format="json",
                    HTTP_X_CSRFTOKEN=token,
                )
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )

    def test_get_login_returns_405(self):
        response = self.client.get(self.login_url)

        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )

    def test_failed_login_does_not_establish_session(self):
        client = APIClient(enforce_csrf_checks=True)
        response = self.login(client, "test_ot1", "wrong-password")

        self.assertEqual(
            response.status_code, status.HTTP_401_UNAUTHORIZED
        )
        me_response = client.get(self.me_url)
        self.assertEqual(me_response.status_code, status.HTTP_403_FORBIDDEN)


class CurrentUserTests(AuthApiTestBase):
    def test_anonymous_me_returns_403(self):
        response = self.client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_authenticated_me_returns_exact_profile(self):
        client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(client, "test_receptionist")

        response = client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assert_profile(response.json(), "test_receptionist")
        self.assertEqual(
            response.json(), login_response.json()["user"]
        )

    def test_repeated_requests_with_same_session_stay_authenticated(self):
        client = APIClient(enforce_csrf_checks=True)
        self.login_ok(client, "test_ot2")

        for _ in range(2):
            response = client.get(self.me_url)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assert_profile(response.json(), "test_ot2")

    def test_separate_clients_maintain_independent_sessions(self):
        client_a = APIClient(enforce_csrf_checks=True)
        client_b = APIClient(enforce_csrf_checks=True)
        self.login_ok(client_a, "test_ot1")
        self.login_ok(client_b, "test_ot2")

        response_a = client_a.get(self.me_url)
        response_b = client_b.get(self.me_url)

        self.assertEqual(response_a.status_code, status.HTTP_200_OK)
        self.assertEqual(response_b.status_code, status.HTTP_200_OK)
        self.assert_profile(response_a.json(), "test_ot1")
        self.assert_profile(response_b.json(), "test_ot2")
        self.assertEqual(response_a.json()["id"], self.ot1.pk)
        self.assertEqual(response_b.json()["id"], self.ot2.pk)


class LogoutTests(AuthApiTestBase):
    def test_authenticated_logout_returns_204_empty_body(self):
        client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(client, "test_owner")

        response = self.logout(client, login_response.json()["csrfToken"])

        self.assertEqual(
            response.status_code, status.HTTP_204_NO_CONTENT
        )
        self.assertEqual(response.content, b"")

    def test_me_rejected_after_logout(self):
        client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(client, "test_owner")
        self.logout(client, login_response.json()["csrfToken"])

        response = client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_logout_is_rejected(self):
        token = self.csrf_token(self.client)
        response = self.logout(self.client, token)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_get_logout_returns_405_for_authenticated_user(self):
        client = APIClient(enforce_csrf_checks=True)
        self.login_ok(client, "test_owner")

        response = client.get(self.logout_url)

        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )

    def test_logout_does_not_invalidate_other_sessions(self):
        client_a = APIClient(enforce_csrf_checks=True)
        client_b = APIClient(enforce_csrf_checks=True)
        login_a = self.login_ok(client_a, "test_ot1")
        self.login_ok(client_b, "test_ot2")

        self.logout(client_a, login_a.json()["csrfToken"])

        self.assertEqual(
            client_a.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            client_b.get(self.me_url).status_code, status.HTTP_200_OK
        )

    def test_user_can_log_in_again_after_logout(self):
        client = APIClient(enforce_csrf_checks=True)
        first_login = self.login_ok(client, "test_ot1")
        self.logout(client, first_login.json()["csrfToken"])

        second_login = self.login_ok(client, "test_ot1")
        me_response = client.get(self.me_url)

        self.assertEqual(
            second_login.status_code, status.HTTP_200_OK
        )
        self.assert_profile(me_response.json(), "test_ot1")


class AuthLifecycleTests(AuthApiTestBase):
    def test_complete_authentication_lifecycle(self):
        client = APIClient(enforce_csrf_checks=True)

        me_before = client.get(self.me_url)
        self.assertEqual(me_before.status_code, status.HTTP_403_FORBIDDEN)

        csrf_response = client.get(self.csrf_url)
        self.assertEqual(csrf_response.status_code, status.HTTP_200_OK)
        self.assertTrue(csrf_response.json()["csrfToken"])

        login_response = self.login(client, "test_ot1", self.passwords["test_ot1"])
        self.assertEqual(
            login_response.status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            set(login_response.json()), {"user", "csrfToken"}
        )
        self.assert_profile(login_response.json()["user"], "test_ot1")

        me_response = client.get(self.me_url)
        self.assertEqual(me_response.status_code, status.HTTP_200_OK)
        self.assert_profile(me_response.json(), "test_ot1")

        logout_response = self.logout(
            client, login_response.json()["csrfToken"]
        )
        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )
        self.assertEqual(logout_response.content, b"")

        me_after = client.get(self.me_url)
        self.assertEqual(me_after.status_code, status.HTTP_403_FORBIDDEN)
