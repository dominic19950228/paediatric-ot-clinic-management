"""HTTP integration tests for the daily appointment endpoint."""

from datetime import date, datetime, timezone

from django.contrib.auth.models import Group, Permission
from django.urls import reverse

from .models import Appointment, Client, Room, Site
from .roles import Role
from .test_auth_api import AuthApiTestBase

VALID_DATE = "2027-05-05"
INVALID_DATE = "not-a-date"


class DailyAppointmentHttpTests(AuthApiTestBase):
    """Verify authentication, negotiation, methods and cache protection."""

    def setUp(self):
        super().setUp()
        self.appointments_url = reverse("clinic_api:appointment-list")

    def get_group(self, name):
        return Group.objects.get(name=name)

    def get_clinic_permission(self, model, codename):
        return Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model=model,
            codename=codename,
        )

    def remove_group_permission(self, group, model, codename):
        permission = self.get_clinic_permission(model, codename)
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)
        self.assertNotIn(permission, group.permissions.all())
        return permission

    def get_appointments(self, params=None, **extra):
        if params is None:
            params = {"date": VALID_DATE}
        return self.client.get(self.appointments_url, params, **extra)

    def assert_private_no_store(self, response):
        directives = {
            directive.strip().lower()
            for directive in response["Cache-Control"].split(",")
        }
        self.assertIn("private", directives)
        self.assertIn("no-store", directives)

    def test_url_registration(self):
        self.assertEqual(
            reverse("clinic_api:appointment-list"),
            "/api/v1/appointments/",
        )

    def test_anonymous_request_returns_forbidden_json_without_results(self):
        response = self.get_appointments(HTTP_ACCEPT="application/json")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response["Content-Type"], "application/json")
        payload = response.json()
        self.assertNotIn("results", payload)
        self.assertIn("detail", payload)

    def test_permission_check_precedes_date_validation(self):
        scenarios = (
            ("missing_date", {}, "application/json"),
            ("invalid_date", {"date": INVALID_DATE}, "application/json"),
            ("unsupported_parameter", {"page": "2"}, "application/json"),
            (
                "format_override",
                {"date": VALID_DATE, "format": "xml"},
                "application/json",
            ),
        )
        for scenario, params, accept in scenarios:
            with self.subTest(scenario=scenario):
                response = self.get_appointments(
                    params, HTTP_ACCEPT=accept
                )

                self.assertEqual(response.status_code, 403)
                self.assertEqual(
                    response["Content-Type"], "application/json"
                )

    def test_authenticated_user_without_workspace_role_is_denied(self):
        self.login_ok(self.client, self.no_roles.username)

        response = self.get_appointments(HTTP_ACCEPT="application/json")

        self.assertEqual(response.status_code, 403)
        me_response = self.client.get(self.me_url)
        self.assertEqual(me_response.status_code, 200)
        self.assertEqual(
            me_response.json()["username"], self.no_roles.username
        )

    def test_missing_required_permission_can_be_restored_live(self):
        owner_group = self.get_group(Role.OWNER.value)
        self.login_ok(self.client, self.owner.username)

        permission = self.remove_group_permission(
            owner_group, "appointment", "view_appointment"
        )
        denied_response = self.get_appointments(HTTP_ACCEPT="application/json")
        self.assertEqual(denied_response.status_code, 403)

        owner_group.permissions.add(permission)
        self.assertIn(permission, owner_group.permissions.all())
        allowed_response = self.get_appointments(
            HTTP_ACCEPT="application/json"
        )
        self.assertEqual(allowed_response.status_code, 200)

    def test_missing_view_client_permission_precedes_invalid_date(self):
        receptionist_group = self.get_group(Role.RECEPTIONIST.value)
        self.login_ok(self.client, self.receptionist.username)
        self.remove_group_permission(
            receptionist_group, "client", "view_client"
        )

        response = self.get_appointments(
            {"date": INVALID_DATE}, HTTP_ACCEPT="application/json"
        )

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("results", response.json())

    def test_accepted_json_representations_return_success(self):
        self.login_ok(self.client, self.owner.username)
        scenarios = (
            ("missing_accept", None),
            ("application_json", "application/json"),
            ("wildcard", "*/*"),
        )
        for scenario, accept in scenarios:
            with self.subTest(scenario=scenario):
                extra = {} if accept is None else {"HTTP_ACCEPT": accept}
                response = self.get_appointments(**extra)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response["Content-Type"], "application/json"
                )

    def test_unsupported_accept_headers_return_406(self):
        self.login_ok(self.client, self.owner.username)
        for accept in ("text/html", "application/xml"):
            with self.subTest(accept=accept):
                response = self.get_appointments(HTTP_ACCEPT=accept)

                self.assertEqual(response.status_code, 406)

    def test_successful_response_has_private_no_store_cache_control(self):
        self.login_ok(self.client, self.owner.username)

        response = self.get_appointments(HTTP_ACCEPT="application/json")

        self.assertEqual(response.status_code, 200)
        self.assert_private_no_store(response)

    def test_error_responses_have_private_no_store_cache_control(self):
        anonymous_response = self.get_appointments(
            HTTP_ACCEPT="application/json"
        )
        self.assertEqual(anonymous_response.status_code, 403)

        self.login_ok(self.client, self.owner.username)
        invalid_date_response = self.get_appointments(
            {"date": INVALID_DATE}, HTTP_ACCEPT="application/json"
        )
        self.assertEqual(invalid_date_response.status_code, 400)

        unsupported_accept_response = self.get_appointments(
            HTTP_ACCEPT="text/html"
        )
        self.assertEqual(unsupported_accept_response.status_code, 406)

        scenarios = (
            ("anonymous_403", anonymous_response),
            ("invalid_date_400", invalid_date_response),
            ("unsupported_accept_406", unsupported_accept_response),
        )
        for scenario, response in scenarios:
            with self.subTest(scenario=scenario):
                self.assert_private_no_store(response)

    def test_unsupported_write_methods_return_405_without_mutation(self):
        site = Site.objects.create(code="S1")
        room = Room.objects.create(code="R1", site=site)
        child = Client.objects.create(
            code="C01",
            name="Synthetic Child",
            dob=date(2015, 1, 1),
            assigned_therapist=self.therapist_ot1,
        )
        Appointment.objects.create(
            code="A01",
            client=child,
            therapist=self.therapist_ot1,
            room=room,
            start=datetime(2027, 5, 5, 13, 0, tzinfo=timezone.utc),
            end=datetime(2027, 5, 5, 14, 0, tzinfo=timezone.utc),
            status=Appointment.Status.CONFIRMED,
        )
        snapshot = list(Appointment.objects.order_by("pk").values())
        self.assertEqual(len(snapshot), 1)

        login_response = self.login_ok(self.client, self.owner.username)
        csrf_token = login_response.json()["csrfToken"]
        self.assertTrue(csrf_token)
        request_url = f"{self.appointments_url}?date={VALID_DATE}"

        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(
                    request_url,
                    data={},
                    format="json",
                    HTTP_X_CSRFTOKEN=csrf_token,
                    HTTP_ACCEPT="application/json",
                )

                self.assertEqual(response.status_code, 405)
                self.assertEqual(
                    list(Appointment.objects.order_by("pk").values()),
                    snapshot,
                )

    def test_head_and_options_support(self):
        self.login_ok(self.client, self.owner.username)

        head_response = self.client.head(
            self.appointments_url,
            {"date": VALID_DATE},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(head_response.status_code, 200)
        self.assertEqual(head_response.content, b"")

        options_response = self.client.options(self.appointments_url)
        self.assertEqual(options_response.status_code, 200)
        allowed_methods = {
            method.strip()
            for method in options_response["Allow"].split(",")
        }
        for method in ("GET", "HEAD", "OPTIONS"):
            self.assertIn(method, allowed_methods)
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            self.assertNotIn(method, allowed_methods)
