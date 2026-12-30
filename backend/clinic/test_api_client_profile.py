"""Contract and security tests for the client profile API."""

from datetime import date
from urllib.parse import urlencode

from django.contrib.auth.models import Group, Permission
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Appointment, Client, ClientGuardian, Guardian
from .roles import Role
from .test_auth_api import AuthApiTestBase

_GUARDIAN_DATA = {
    "G01": ("Demo Guardian 01", "g1@example.invalid"),
    "G02": ("Demo Guardian 02", "g2@example.invalid"),
    "G03": ("Demo Guardian 03", "g3@example.invalid"),
    "G04": ("Demo Guardian 04", "g4@example.invalid"),
}
_PROFILE_KEYS = {
    "code",
    "name",
    "status",
    "assigned_therapist_code",
    "contacts",
}
_CONTACT_KEYS = {"code", "name", "email", "is_primary"}


class ClientProfileApiTests(AuthApiTestBase):
    """Verify the client profile contract before endpoint implementation."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.c01 = Client.objects.create(
            code="C01",
            name="Demo Child 01",
            dob=date(2015, 1, 1),
            status=Client.Status.ACTIVE,
            assigned_therapist=cls.therapist_ot1,
        )
        cls.c02 = Client.objects.create(
            code="C02",
            name="Demo Child 02",
            dob=date(2016, 2, 2),
            status=Client.Status.ACTIVE,
            assigned_therapist=cls.therapist_ot2,
        )
        cls.c03 = Client.objects.create(
            code="C03",
            name="Demo Child 03",
            dob=date(2017, 3, 3),
            status=Client.Status.ACTIVE,
            assigned_therapist=cls.therapist_ot1,
        )
        cls.c04 = Client.objects.create(
            code="C04",
            name="Demo Child 04",
            dob=date(2018, 4, 4),
            status=Client.Status.INACTIVE,
            assigned_therapist=cls.therapist_ot1,
        )
        cls.c05 = Client.objects.create(
            code="C05",
            name="Demo Child 05",
            dob=date(2019, 5, 5),
            status=Client.Status.WAITING,
            assigned_therapist=cls.therapist_ot1,
        )
        cls.c06 = Client.objects.create(
            code="C06",
            name="Demo Child 06",
            dob=date(2020, 6, 6),
            status=Client.Status.ACTIVE,
            assigned_therapist=None,
        )

        cls.g01 = Guardian.objects.create(
            code="G01",
            name="Demo Guardian 01",
            email="g1@example.invalid",
        )
        cls.g02 = Guardian.objects.create(
            code="G02",
            name="Demo Guardian 02",
            email="g2@example.invalid",
        )
        cls.g03 = Guardian.objects.create(
            code="G03",
            name="Demo Guardian 03",
            email="g3@example.invalid",
        )
        cls.g04 = Guardian.objects.create(
            code="G04",
            name="Demo Guardian 04",
            email="g4@example.invalid",
        )

        ClientGuardian.objects.create(
            client=cls.c01,
            guardian=cls.g03,
            is_primary=False,
        )
        ClientGuardian.objects.create(
            client=cls.c01,
            guardian=cls.g01,
            is_primary=False,
        )
        ClientGuardian.objects.create(
            client=cls.c01,
            guardian=cls.g02,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=cls.c02,
            guardian=cls.g01,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=cls.c02,
            guardian=cls.g04,
            is_primary=False,
        )
        ClientGuardian.objects.create(
            client=cls.c04,
            guardian=cls.g03,
            is_primary=False,
        )

    def create_authenticated_client(self, username):
        client = APIClient(enforce_csrf_checks=True)
        self.login_ok(client, username)
        return client

    def client_profile_url(self, code, *, params=None):
        url = reverse(
            "clinic_api:client-detail",
            kwargs={"code": code},
        )
        if params:
            url = f"{url}?{urlencode(params)}"
        return url

    def request_client_profile(
        self,
        client,
        code,
        *,
        params=None,
        accept="application/json",
    ):
        extra = {}
        if accept is not None:
            extra["HTTP_ACCEPT"] = accept
        return client.get(
            self.client_profile_url(code, params=params),
            **extra,
        )

    def expected_contact(self, code, is_primary):
        name, email = _GUARDIAN_DATA[code]
        return {
            "code": code,
            "name": name,
            "email": email,
            "is_primary": is_primary,
        }

    def expected_c01(self, assigned_therapist_code="OT1"):
        return {
            "code": "C01",
            "name": "Demo Child 01",
            "status": "active",
            "assigned_therapist_code": assigned_therapist_code,
            "contacts": [
                self.expected_contact("G02", True),
                self.expected_contact("G01", False),
                self.expected_contact("G03", False),
            ],
        }

    def expected_c02(self):
        return {
            "code": "C02",
            "name": "Demo Child 02",
            "status": "active",
            "assigned_therapist_code": "OT2",
            "contacts": [
                self.expected_contact("G01", True),
                self.expected_contact("G04", False),
            ],
        }

    def expected_c03(self):
        return {
            "code": "C03",
            "name": "Demo Child 03",
            "status": "active",
            "assigned_therapist_code": "OT1",
            "contacts": [],
        }

    def expected_c04(self):
        return {
            "code": "C04",
            "name": "Demo Child 04",
            "status": "inactive",
            "assigned_therapist_code": "OT1",
            "contacts": [self.expected_contact("G03", False)],
        }

    def expected_c05(self):
        return {
            "code": "C05",
            "name": "Demo Child 05",
            "status": "waiting",
            "assigned_therapist_code": "OT1",
            "contacts": [],
        }

    def expected_c06(self):
        return {
            "code": "C06",
            "name": "Demo Child 06",
            "status": "active",
            "assigned_therapist_code": None,
            "contacts": [],
        }

    def assert_client_profile_response(self, response, expected):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        payload = response.json()
        self.assertIsInstance(payload, dict)
        self.assertEqual(set(payload), _PROFILE_KEYS)
        self.assertIsInstance(payload["contacts"], list)
        for contact in payload["contacts"]:
            self.assertIsInstance(contact, dict)
            self.assertEqual(set(contact), _CONTACT_KEYS)
            self.assertIsInstance(contact["is_primary"], bool)
        self.assertEqual(payload, expected)
        return payload

    def assert_not_found_response(self, response):
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"detail": "Not found."})

    def assert_forbidden_response(self, response):
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response["Content-Type"], "application/json")
        payload = response.json()
        self.assertIsInstance(payload, dict)
        self.assertEqual(set(payload), {"detail"})
        self.assertIsInstance(payload["detail"], str)
        self.assertTrue(payload["detail"])
        return payload

    def assert_unsupported_query_response(self, response):
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(
            response.json(), {"detail": "Unsupported query parameter."}
        )

    def assert_private_no_store(self, response):
        cache_control = response.headers.get("Cache-Control")
        self.assertIsNotNone(cache_control)
        directives = {
            directive.strip().lower()
            for directive in cache_control.split(",")
        }
        self.assertIn("private", directives)
        self.assertIn("no-store", directives)

    def get_clinic_permission(self, model, codename):
        return Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model=model,
            codename=codename,
        )

    def remove_group_permission(self, group, permission):
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)
        self.assertNotIn(permission, group.permissions.all())

    def restore_group_permission(self, group, permission):
        group.permissions.add(permission)
        self.assertIn(permission, group.permissions.all())

    def test_url_registration(self):
        self.assertEqual(
            reverse(
                "clinic_api:client-detail",
                kwargs={"code": "C01"},
            ),
            "/api/v1/clients/C01/",
        )

    def test_owner_receives_exact_client_profile(self):
        owner_client = self.create_authenticated_client(self.owner.username)

        response = self.request_client_profile(owner_client, "C01")

        self.assert_client_profile_response(response, self.expected_c01())

    def test_receptionist_can_access_clients_and_contacts(self):
        receptionist_client = self.create_authenticated_client(
            self.receptionist.username
        )

        response_c01 = self.request_client_profile(
            receptionist_client, "C01"
        )
        response_c02 = self.request_client_profile(
            receptionist_client, "C02"
        )

        self.assert_client_profile_response(
            response_c01, self.expected_c01()
        )
        self.assert_client_profile_response(
            response_c02, self.expected_c02()
        )

    def test_linked_ot_can_access_assigned_client_without_appointment(self):
        ot1_client = self.create_authenticated_client(self.ot1.username)
        self.assertEqual(Appointment.objects.count(), 0)

        response = self.request_client_profile(ot1_client, "C01")

        payload = self.assert_client_profile_response(
            response, self.expected_c01()
        )
        self.assertEqual(
            [contact["code"] for contact in payload["contacts"]],
            ["G02", "G01", "G03"],
        )

    def test_ot_cannot_access_another_therapists_client(self):
        ot1_client = self.create_authenticated_client(self.ot1.username)
        ot2_client = self.create_authenticated_client(self.ot2.username)

        response_ot1_c02 = self.request_client_profile(ot1_client, "C02")
        response_ot2_c01 = self.request_client_profile(ot2_client, "C01")

        self.assert_not_found_response(response_ot1_c02)
        self.assert_not_found_response(response_ot2_c01)
        for response in (response_ot1_c02, response_ot2_c01):
            body = response.content.decode()
            for sensitive_value in (
                "C01",
                "C02",
                "Demo Child",
                "Demo Guardian",
                "example.invalid",
            ):
                self.assertNotIn(sensitive_value, body)

    def test_shared_guardian_isolated_by_client_relationship(self):
        ot1_client = self.create_authenticated_client(self.ot1.username)
        ot2_client = self.create_authenticated_client(self.ot2.username)

        response_c01 = self.request_client_profile(ot1_client, "C01")
        response_c02 = self.request_client_profile(ot2_client, "C02")

        payload_c01 = self.assert_client_profile_response(
            response_c01, self.expected_c01()
        )
        payload_c02 = self.assert_client_profile_response(
            response_c02, self.expected_c02()
        )
        self.assertEqual(
            [contact["code"] for contact in payload_c01["contacts"]],
            ["G02", "G01", "G03"],
        )
        self.assertEqual(
            [contact["code"] for contact in payload_c02["contacts"]],
            ["G01", "G04"],
        )
        contacts_c01 = {
            contact["code"]: contact for contact in payload_c01["contacts"]
        }
        contacts_c02 = {
            contact["code"]: contact for contact in payload_c02["contacts"]
        }
        self.assertIs(contacts_c01["G01"]["is_primary"], False)
        self.assertIs(contacts_c02["G01"]["is_primary"], True)

        c01_body = response_c01.content.decode()
        for forbidden in (
            "C02",
            "Demo Child 02",
            "G04",
            "Demo Guardian 04",
            "g4@example.invalid",
        ):
            self.assertNotIn(forbidden, c01_body)
        c02_body = response_c02.content.decode()
        for forbidden in (
            "C01",
            "Demo Child 01",
            "G02",
            "Demo Guardian 02",
            "g2@example.invalid",
            "G03",
            "Demo Guardian 03",
            "g3@example.invalid",
        ):
            self.assertNotIn(forbidden, c02_body)

    def test_client_without_contacts_returns_empty_list(self):
        ot1_client = self.create_authenticated_client(self.ot1.username)

        response = self.request_client_profile(ot1_client, "C03")

        payload = self.assert_client_profile_response(
            response, self.expected_c03()
        )
        self.assertIsInstance(payload["contacts"], list)
        self.assertEqual(payload["contacts"], [])

    def test_inactive_and_waiting_client_visibility(self):
        ot1_client = self.create_authenticated_client(self.ot1.username)
        for code in ("C04", "C05"):
            with self.subTest(role="ot1", code=code):
                response = self.request_client_profile(ot1_client, code)
                self.assert_not_found_response(response)

        owner_client = self.create_authenticated_client(self.owner.username)
        receptionist_client = self.create_authenticated_client(
            self.receptionist.username
        )
        self.assertEqual(self.c04.status, Client.Status.INACTIVE)
        self.assertEqual(self.c05.status, Client.Status.WAITING)
        for role_name, client in (
            ("owner", owner_client),
            ("receptionist", receptionist_client),
        ):
            for code in ("C04", "C05"):
                with self.subTest(role=role_name, code=code):
                    response = self.request_client_profile(client, code)
                    expected = (
                        self.expected_c04()
                        if code == "C04"
                        else self.expected_c05()
                    )
                    payload = self.assert_client_profile_response(
                        response, expected
                    )
                    self.assertEqual(
                        payload["status"],
                        "inactive" if code == "C04" else "waiting",
                    )
                    if code == "C04":
                        self.assertEqual(
                            [contact["code"] for contact in payload["contacts"]],
                            ["G03"],
                        )
                        self.assertIs(
                            payload["contacts"][0]["is_primary"], False
                        )

    def test_unassigned_client_visibility_and_null_therapist(self):
        owner_client = self.create_authenticated_client(self.owner.username)
        ot1_client = self.create_authenticated_client(self.ot1.username)

        owner_response = self.request_client_profile(owner_client, "C06")
        ot1_response = self.request_client_profile(ot1_client, "C06")

        owner_payload = self.assert_client_profile_response(
            owner_response, self.expected_c06()
        )
        self.assertIn("assigned_therapist_code", owner_payload)
        self.assertIsNone(owner_payload["assigned_therapist_code"])
        self.assert_not_found_response(ot1_response)

    def test_missing_case_mismatched_and_overlength_codes_return_not_found(
        self,
    ):
        owner_client = self.create_authenticated_client(self.owner.username)
        invalid_codes = (
            "C999",
            "c01",
            "C" + "9" * 20,
        )
        for code in invalid_codes:
            with self.subTest(code=code):
                response = self.request_client_profile(owner_client, code)
                self.assert_not_found_response(response)

    def test_anonymous_and_unauthorised_users_are_forbidden(self):
        anonymous_client = APIClient(enforce_csrf_checks=True)
        anonymous_response = self.request_client_profile(
            anonymous_client, "C01"
        )
        self.assert_forbidden_response(anonymous_response)

        no_roles_client = self.create_authenticated_client(
            self.no_roles.username
        )
        no_roles_response = self.request_client_profile(
            no_roles_client, "C01"
        )
        self.assert_forbidden_response(no_roles_response)

        for response in (anonymous_response, no_roles_response):
            body = response.content.decode()
            for sensitive_value in (
                "C01",
                "Demo Child 01",
                "G01",
                "Demo Guardian 01",
                "g1@example.invalid",
            ):
                self.assertNotIn(sensitive_value, body)

    def test_required_client_profile_permissions_are_enforced_and_restored(
        self,
    ):
        owner_client = self.create_authenticated_client(self.owner.username)
        owner_group = Group.objects.get(name=Role.OWNER.value)
        required_permissions = (
            ("client", "view_client"),
            ("guardian", "view_guardian"),
            ("clientguardian", "view_clientguardian"),
        )

        for model, codename in required_permissions:
            with self.subTest(permission=codename):
                permission = self.get_clinic_permission(model, codename)
                self.assertIn(permission, owner_group.permissions.all())

                initial_response = self.request_client_profile(
                    owner_client, "C01"
                )
                self.assert_client_profile_response(
                    initial_response, self.expected_c01()
                )

                try:
                    self.remove_group_permission(owner_group, permission)

                    denied_c01 = self.request_client_profile(
                        owner_client, "C01"
                    )
                    self.assert_forbidden_response(denied_c01)

                    denied_c03 = self.request_client_profile(
                        owner_client, "C03"
                    )
                    self.assert_forbidden_response(denied_c03)
                finally:
                    self.restore_group_permission(owner_group, permission)

                restored_response = self.request_client_profile(
                    owner_client, "C01"
                )
                self.assert_client_profile_response(
                    restored_response, self.expected_c01()
                )

    def test_direct_and_unrelated_group_grants_cannot_restore_access(self):
        receptionist_client = self.create_authenticated_client(
            self.receptionist.username
        )
        receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        auditors_group = Group.objects.get(name="Auditors")
        permission = self.get_clinic_permission("guardian", "view_guardian")
        self.assertIn(permission, receptionist_group.permissions.all())

        try:
            self.remove_group_permission(receptionist_group, permission)

            self.receptionist.user_permissions.add(permission)
            self.assertTrue(
                self.receptionist.user_permissions.filter(
                    pk=permission.pk
                ).exists()
            )
            direct_response = self.request_client_profile(
                receptionist_client, "C01"
            )
            self.assert_forbidden_response(direct_response)

            auditors_group.permissions.add(permission)
            self.receptionist.groups.add(auditors_group)
            self.assertTrue(
                self.receptionist.groups.filter(
                    pk=auditors_group.pk
                ).exists()
            )
            self.assertTrue(
                auditors_group.permissions.filter(
                    pk=permission.pk
                ).exists()
            )
            self.assertTrue(
                self.receptionist.user_permissions.filter(
                    pk=permission.pk
                ).exists()
            )
            self.assertNotIn(
                permission, receptionist_group.permissions.all()
            )
            unrelated_response = self.request_client_profile(
                receptionist_client, "C01"
            )
            self.assert_forbidden_response(unrelated_response)
        finally:
            self.receptionist.user_permissions.remove(permission)
            self.receptionist.groups.remove(auditors_group)
            auditors_group.permissions.remove(permission)
            receptionist_group.permissions.add(permission)

    def test_hidden_therapist_permission_returns_null_reference(self):
        owner_client = self.create_authenticated_client(self.owner.username)
        owner_group = Group.objects.get(name=Role.OWNER.value)
        permission = self.get_clinic_permission(
            "therapist", "view_therapist"
        )
        self.assertIn(permission, owner_group.permissions.all())

        try:
            self.remove_group_permission(owner_group, permission)

            hidden_response = self.request_client_profile(
                owner_client, "C01"
            )
            hidden_payload = self.assert_client_profile_response(
                hidden_response,
                self.expected_c01(assigned_therapist_code=None),
            )
            self.assertIn("assigned_therapist_code", hidden_payload)
            self.assertIsNone(hidden_payload["assigned_therapist_code"])
        finally:
            self.restore_group_permission(owner_group, permission)

        restored_response = self.request_client_profile(
            owner_client, "C01"
        )
        restored_payload = self.assert_client_profile_response(
            restored_response, self.expected_c01()
        )
        self.assertEqual(restored_payload["assigned_therapist_code"], "OT1")

    def test_appointment_permission_is_independent_of_client_profile_access(self):
        receptionist_client = self.create_authenticated_client(
            self.receptionist.username
        )
        receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        permission = self.get_clinic_permission(
            "appointment", "view_appointment"
        )
        self.assertIn(permission, receptionist_group.permissions.all())

        try:
            self.remove_group_permission(receptionist_group, permission)

            response = self.request_client_profile(
                receptionist_client, "C01"
            )
            self.assert_client_profile_response(
                response, self.expected_c01()
            )
        finally:
            self.restore_group_permission(receptionist_group, permission)

    def test_client_reassignment_updates_ot_access_without_relogin(self):
        ot1_client = self.create_authenticated_client(self.ot1.username)
        ot2_client = self.create_authenticated_client(self.ot2.username)
        child_c01 = Client.objects.get(pk=self.c01.pk)
        self.assertEqual(
            child_c01.assigned_therapist_id, self.therapist_ot1.pk
        )

        initial_ot1 = self.request_client_profile(ot1_client, "C01")
        initial_ot2 = self.request_client_profile(ot2_client, "C01")
        self.assert_client_profile_response(
            initial_ot1, self.expected_c01()
        )
        self.assert_not_found_response(initial_ot2)

        child_c01.assigned_therapist = self.therapist_ot2
        child_c01.save(update_fields=["assigned_therapist"])
        try:
            reassigned_ot1 = self.request_client_profile(ot1_client, "C01")
            reassigned_ot2 = self.request_client_profile(ot2_client, "C01")

            self.assert_not_found_response(reassigned_ot1)
            reassigned_payload = self.assert_client_profile_response(
                reassigned_ot2,
                self.expected_c01(assigned_therapist_code="OT2"),
            )
            self.assertEqual(
                [
                    contact["code"]
                    for contact in reassigned_payload["contacts"]
                ],
                ["G02", "G01", "G03"],
            )
        finally:
            child_c01.assigned_therapist = self.therapist_ot1
            child_c01.save(update_fields=["assigned_therapist"])

        restored_ot1 = self.request_client_profile(ot1_client, "C01")
        restored_ot2 = self.request_client_profile(ot2_client, "C01")
        self.assert_client_profile_response(
            restored_ot1, self.expected_c01()
        )
        self.assert_not_found_response(restored_ot2)

    def test_query_parameters_are_rejected_after_permission_checks(self):
        owner_client = self.create_authenticated_client(self.owner.username)
        query_parameters = (
            ("page", {"page": "1"}),
            ("format_json", {"format": "json"}),
            ("format_xml", {"format": "xml"}),
            ("include", {"include": "guardians"}),
            ("client", {"client": "C02"}),
        )
        for scenario, params in query_parameters:
            with self.subTest(scenario=scenario):
                response = self.request_client_profile(
                    owner_client, "C01", params=params
                )
                self.assert_unsupported_query_response(response)

        anonymous_client = APIClient(enforce_csrf_checks=True)
        anonymous_response = self.request_client_profile(
            anonymous_client,
            "C01",
            params={"page": "1"},
            accept="application/json",
        )
        self.assert_forbidden_response(anonymous_response)

        missing_response = self.request_client_profile(
            owner_client,
            "C999",
            params={"page": "1"},
        )
        self.assert_unsupported_query_response(missing_response)

    def test_http_methods_content_negotiation_and_cache_protection(self):
        owner_client = APIClient(enforce_csrf_checks=True)
        login_response = self.login_ok(owner_client, self.owner.username)
        csrf_token = login_response.json()["csrfToken"]
        self.assertTrue(csrf_token)
        profile_url = self.client_profile_url("C01")

        get_response = self.request_client_profile(owner_client, "C01")
        self.assert_client_profile_response(
            get_response, self.expected_c01()
        )
        self.assert_private_no_store(get_response)

        head_response = owner_client.head(
            profile_url, HTTP_ACCEPT="application/json"
        )
        self.assertEqual(head_response.status_code, 200)
        self.assertEqual(head_response.content, b"")

        options_response = owner_client.options(
            profile_url, HTTP_ACCEPT="application/json"
        )
        self.assertEqual(options_response.status_code, 200)
        allowed_methods = {
            method.strip()
            for method in options_response["Allow"].split(",")
        }
        for method in ("GET", "HEAD", "OPTIONS"):
            self.assertIn(method, allowed_methods)
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            self.assertNotIn(method, allowed_methods)

        html_response = self.request_client_profile(
            owner_client, "C01", accept="text/html"
        )
        self.assertEqual(html_response.status_code, 406)
        self.assert_private_no_store(html_response)
        xml_response = self.request_client_profile(
            owner_client, "C01", accept="application/xml"
        )
        self.assertEqual(xml_response.status_code, 406)

        client_snapshot = list(Client.objects.order_by("pk").values())
        guardian_snapshot = list(Guardian.objects.order_by("pk").values())
        link_snapshot = list(
            ClientGuardian.objects.order_by("pk").values()
        )
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                response = getattr(owner_client, method)(
                    profile_url,
                    data={},
                    format="json",
                    HTTP_X_CSRFTOKEN=csrf_token,
                    HTTP_ACCEPT="application/json",
                )
                self.assertEqual(response.status_code, 405)
                self.assert_private_no_store(response)
                self.assertEqual(
                    list(Client.objects.order_by("pk").values()),
                    client_snapshot,
                )
                self.assertEqual(
                    list(Guardian.objects.order_by("pk").values()),
                    guardian_snapshot,
                )
                self.assertEqual(
                    list(
                        ClientGuardian.objects.order_by("pk").values()
                    ),
                    link_snapshot,
                )

        bad_request_response = self.request_client_profile(
            owner_client, "C01", params={"page": "1"}
        )
        self.assertEqual(bad_request_response.status_code, 400)
        self.assert_private_no_store(bad_request_response)

        anonymous_response = self.request_client_profile(
            APIClient(enforce_csrf_checks=True), "C01"
        )
        self.assertEqual(anonymous_response.status_code, 403)
        self.assert_private_no_store(anonymous_response)

        not_found_response = self.request_client_profile(
            owner_client, "C999"
        )
        self.assertEqual(not_found_response.status_code, 404)
        self.assert_private_no_store(not_found_response)
