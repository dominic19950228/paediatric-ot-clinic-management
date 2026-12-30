"""Security integration tests for the daily appointment API."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.contrib.auth.models import Group, Permission
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Appointment, Client, Room, Site
from .roles import Role
from .test_auth_api import AuthApiTestBase

DATE = "2027-05-05"
SYDNEY = ZoneInfo("Australia/Sydney")
ALL_APPOINTMENT_CODES = ["A01", "A02", "A03", "A04"]

_EXPECTED_APPOINTMENTS = {
    "A01": {
        "start": "2027-05-05T09:00:00+10:00",
        "end": "2027-05-05T10:00:00+10:00",
        "client_code": "C01",
        "client_name": "Demo Child 01",
        "therapist_code": "OT1",
        "room_code": "R1",
    },
    "A02": {
        "start": "2027-05-05T10:00:00+10:00",
        "end": "2027-05-05T11:00:00+10:00",
        "client_code": "C02",
        "client_name": "Demo Child 02",
        "therapist_code": "OT2",
        "room_code": "R1",
    },
    "A03": {
        "start": "2027-05-05T11:00:00+10:00",
        "end": "2027-05-05T12:00:00+10:00",
        "client_code": "C01",
        "client_name": "Demo Child 01",
        "therapist_code": "OT2",
        "room_code": "R1",
    },
    "A04": {
        "start": "2027-05-05T13:00:00+10:00",
        "end": "2027-05-05T14:00:00+10:00",
        "client_code": "C02",
        "client_name": "Demo Child 02",
        "therapist_code": "OT1",
        "room_code": "R1",
    },
}


class DailyAppointmentSecurityTests(AuthApiTestBase):
    """Verify reassignment, live grants, and reference visibility."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.site_s1 = Site.objects.create(code="S1")
        cls.room_r1 = Room.objects.create(code="R1", site=cls.site_s1)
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
            dob=date(2016, 1, 1),
            status=Client.Status.ACTIVE,
            assigned_therapist=cls.therapist_ot2,
        )
        appointments = (
            (
                "A01",
                cls.c01,
                cls.therapist_ot1,
                9,
                10,
            ),
            (
                "A02",
                cls.c02,
                cls.therapist_ot2,
                10,
                11,
            ),
            (
                "A03",
                cls.c01,
                cls.therapist_ot2,
                11,
                12,
            ),
            (
                "A04",
                cls.c02,
                cls.therapist_ot1,
                13,
                14,
            ),
        )
        for code, client, therapist, start_hour, end_hour in appointments:
            Appointment.objects.create(
                code=code,
                client=client,
                therapist=therapist,
                room=cls.room_r1,
                start=datetime(
                    2027, 5, 5, start_hour, 0, tzinfo=SYDNEY
                ),
                end=datetime(
                    2027, 5, 5, end_hour, 0, tzinfo=SYDNEY
                ),
                status=Appointment.Status.CONFIRMED,
            )

    def create_authenticated_client(self, username):
        client = APIClient(enforce_csrf_checks=True)
        self.login_ok(client, username)
        return client

    def request_daily_appointments(self, client):
        return client.get(
            reverse("clinic_api:appointment-list"),
            {"date": DATE},
            HTTP_ACCEPT="application/json",
        )

    def appointment_codes(self, response):
        self.assertEqual(response.status_code, 200)
        return [item["code"] for item in response.json()["results"]]

    def assert_exact_appointment_codes(self, response, expected_codes):
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["date"], DATE)
        self.assertEqual(payload["timezone"], "Australia/Sydney")
        self.assertEqual(
            [item["code"] for item in payload["results"]],
            expected_codes,
        )

    def build_expected_results(
        self,
        *,
        hide_room=False,
        hide_therapist=False,
    ):
        results = []
        for code in ALL_APPOINTMENT_CODES:
            spec = _EXPECTED_APPOINTMENTS[code]
            results.append(
                {
                    "code": code,
                    "start": spec["start"],
                    "end": spec["end"],
                    "status": "Confirmed",
                    "client": {
                        "code": spec["client_code"],
                        "name": spec["client_name"],
                    },
                    "therapist_code": (
                        None
                        if hide_therapist
                        else spec["therapist_code"]
                    ),
                    "room_code": None if hide_room else spec["room_code"],
                }
            )
        return results

    def assert_daily_response(self, response, expected_results):
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            payload,
            {
                "date": DATE,
                "timezone": "Australia/Sydney",
                "results": expected_results,
            },
        )
        return payload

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

    def test_client_reassignment_updates_ot_visibility_without_relogin(self):
        ot1_client = self.create_authenticated_client(self.ot1.username)
        ot2_client = self.create_authenticated_client(self.ot2.username)
        child_c01 = Client.objects.get(pk=self.c01.pk)
        self.assertEqual(
            child_c01.assigned_therapist_id, self.therapist_ot1.pk
        )

        self.assert_exact_appointment_codes(
            self.request_daily_appointments(ot1_client), ["A01"]
        )
        self.assert_exact_appointment_codes(
            self.request_daily_appointments(ot2_client), ["A02"]
        )

        child_c01.assigned_therapist = self.therapist_ot2
        child_c01.save(update_fields=["assigned_therapist"])
        try:
            ot1_after = self.request_daily_appointments(ot1_client)
            ot2_after = self.request_daily_appointments(ot2_client)

            self.assert_exact_appointment_codes(ot1_after, [])
            self.assert_exact_appointment_codes(
                ot2_after, ["A02", "A03"]
            )
            self.assertNotIn("A01", self.appointment_codes(ot2_after))
            self.assertNotIn("A04", self.appointment_codes(ot1_after))
            self.assertNotIn("A04", self.appointment_codes(ot2_after))
        finally:
            child_c01.assigned_therapist = self.therapist_ot1
            child_c01.save(update_fields=["assigned_therapist"])

        self.assert_exact_appointment_codes(
            self.request_daily_appointments(ot1_client), ["A01"]
        )
        self.assert_exact_appointment_codes(
            self.request_daily_appointments(ot2_client), ["A02"]
        )

    def test_required_permissions_are_revoked_and_restored_without_relogin(
        self,
    ):
        owner_client = self.create_authenticated_client(self.owner.username)
        self.assert_exact_appointment_codes(
            self.request_daily_appointments(owner_client),
            ALL_APPOINTMENT_CODES,
        )
        owner_group = Group.objects.get(name=Role.OWNER.value)
        required_permissions = (
            ("appointment", "view_appointment"),
            ("client", "view_client"),
        )

        for model, codename in required_permissions:
            with self.subTest(permission=codename):
                permission = self.get_clinic_permission(model, codename)
                self.assertIn(permission, owner_group.permissions.all())
                try:
                    self.remove_group_permission(owner_group, permission)

                    denied_response = self.request_daily_appointments(
                        owner_client
                    )
                    self.assertEqual(denied_response.status_code, 403)
                    payload = denied_response.json()
                    self.assertIsInstance(payload, dict)
                    self.assertIn("detail", payload)
                    self.assertIsInstance(payload["detail"], str)
                    self.assertTrue(payload["detail"])
                    self.assertEqual(set(payload), {"detail"})
                    self.assertNotIn("results", payload)
                    serialized_payload = str(payload)
                    for sensitive_value in (
                        "A01",
                        "A02",
                        "A03",
                        "A04",
                        "C01",
                        "C02",
                        "Demo Child",
                    ):
                        self.assertNotIn(
                            sensitive_value, serialized_payload
                        )

                    me_response = owner_client.get(self.me_url)
                    self.assertEqual(me_response.status_code, 200)
                    self.assertEqual(
                        me_response.json()["effective_role"],
                        Role.OWNER.value,
                    )
                finally:
                    self.restore_group_permission(owner_group, permission)

                self.assert_exact_appointment_codes(
                    self.request_daily_appointments(owner_client),
                    ALL_APPOINTMENT_CODES,
                )

    def test_reference_permissions_are_independently_enforced_in_live_session(
        self,
    ):
        receptionist_client = self.create_authenticated_client(
            self.receptionist.username
        )
        receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        room_permission = self.get_clinic_permission("room", "view_room")
        therapist_permission = self.get_clinic_permission(
            "therapist", "view_therapist"
        )
        self.assertIn(
            room_permission, receptionist_group.permissions.all()
        )
        self.assertIn(
            therapist_permission, receptionist_group.permissions.all()
        )

        original_payload = self.assert_daily_response(
            self.request_daily_appointments(receptionist_client),
            self.build_expected_results(),
        )

        try:
            self.remove_group_permission(
                receptionist_group, room_permission
            )
            stage_a_payload = self.assert_daily_response(
                self.request_daily_appointments(receptionist_client),
                self.build_expected_results(hide_room=True),
            )
            self.assertEqual(
                [item["therapist_code"] for item in stage_a_payload["results"]],
                ["OT1", "OT2", "OT2", "OT1"],
            )

            self.remove_group_permission(
                receptionist_group, therapist_permission
            )
            stage_b_payload = self.assert_daily_response(
                self.request_daily_appointments(receptionist_client),
                self.build_expected_results(
                    hide_room=True,
                    hide_therapist=True,
                ),
            )
            self.assertEqual(
                [item["room_code"] for item in stage_b_payload["results"]],
                [None, None, None, None],
            )
            self.assertEqual(
                [
                    item["therapist_code"]
                    for item in stage_b_payload["results"]
                ],
                [None, None, None, None],
            )

            self.restore_group_permission(
                receptionist_group, room_permission
            )
            stage_c_payload = self.assert_daily_response(
                self.request_daily_appointments(receptionist_client),
                self.build_expected_results(hide_therapist=True),
            )
            self.assertEqual(
                [item["room_code"] for item in stage_c_payload["results"]],
                ["R1", "R1", "R1", "R1"],
            )
            self.assertEqual(
                [
                    item["therapist_code"]
                    for item in stage_c_payload["results"]
                ],
                [None, None, None, None],
            )

            self.restore_group_permission(
                receptionist_group, therapist_permission
            )
            stage_d_payload = self.assert_daily_response(
                self.request_daily_appointments(receptionist_client),
                self.build_expected_results(),
            )
            self.assertEqual(stage_d_payload, original_payload)
        finally:
            receptionist_group.permissions.add(room_permission)
            receptionist_group.permissions.add(therapist_permission)
