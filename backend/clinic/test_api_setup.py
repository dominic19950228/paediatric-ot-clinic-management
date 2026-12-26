from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import path, resolve, reverse
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.test import APITestCase
from rest_framework.views import APIView

from .api.views import HealthCheckView


class DefaultsProbeView(APIView):
    """Test-only view that reports the default DRF configuration in use."""

    def get(self, request):
        return Response(
            {
                "authenticator": type(request.successful_authenticator).__name__,
                "authentication_classes": [
                    auth.__name__ for auth in self.authentication_classes
                ],
                "permission_classes": [
                    permission.__name__ for permission in self.permission_classes
                ],
                "page_size": api_settings.PAGE_SIZE,
                "pagination_class": api_settings.DEFAULT_PAGINATION_CLASS.__name__,
            }
        )


# Only used by tests that override ROOT_URLCONF to this module.
urlpatterns = [
    path("__test__/defaults/", DefaultsProbeView.as_view(), name="defaults-probe"),
]


class HealthCheckEndpointTests(APITestCase):
    def setUp(self):
        self.url = reverse("clinic_api:health")

    def test_anonymous_get_returns_200(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_response_contains_exactly_status_ok(self):
        response = self.client.get(self.url)

        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(len(response.json()), 1)

    def test_json_content_type_is_correct(self):
        response = self.client.get(self.url)

        self.assertEqual(response["Content-Type"], "application/json")

    def test_post_returns_405(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_put_returns_405(self):
        response = self.client.put(self.url)

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_patch_returns_405(self):
        response = self.client.patch(self.url)

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_delete_returns_405(self):
        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_named_url_resolves_correctly(self):
        self.assertEqual(self.url, "/api/v1/health/")

        match = resolve(self.url)

        self.assertEqual(match.view_name, "clinic_api:health")
        self.assertEqual(match.namespace, "clinic_api")
        self.assertEqual(match.url_name, "health")
        self.assertIs(match.func.view_class, HealthCheckView)

    def test_health_check_exposes_no_sensitive_information(self):
        response = self.client.get(self.url)

        payload = response.json()
        self.assertEqual(set(payload), {"status"})
        self.assertEqual(payload["status"], "ok")

        rendered = response.content.decode("utf-8").lower()
        for sensitive_term in (
            "database",
            "postgres",
            "debug",
            "secret",
            "password",
            "settings",
            "version",
            "host",
            "environment",
        ):
            with self.subTest(term=sensitive_term):
                self.assertNotIn(sensitive_term, rendered)

    def test_health_check_does_not_query_the_database(self):
        with self.assertNumQueries(0):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)


class RestFrameworkDefaultsTests(APITestCase):
    def test_default_permission_is_authenticated(self):
        self.assertEqual(
            api_settings.DEFAULT_PERMISSION_CLASSES,
            [IsAuthenticated],
        )

        with override_settings(ROOT_URLCONF=__name__):
            response = self.client.get(reverse("defaults-probe"))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_default_authentication_is_session_authentication(self):
        self.assertEqual(
            api_settings.DEFAULT_AUTHENTICATION_CLASSES,
            [SessionAuthentication],
        )

        user = get_user_model().objects.create_user(
            username="api-setup-default-user",
            password="test-only-password",
        )

        with override_settings(ROOT_URLCONF=__name__):
            self.client.force_login(user)
            response = self.client.get(reverse("defaults-probe"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = response.json()
        self.assertEqual(payload["authenticator"], "SessionAuthentication")
        self.assertEqual(
            payload["authentication_classes"],
            ["SessionAuthentication"],
        )

    def test_default_pagination_size_is_25(self):
        self.assertEqual(api_settings.PAGE_SIZE, 25)
        self.assertIs(
            api_settings.DEFAULT_PAGINATION_CLASS,
            PageNumberPagination,
        )
