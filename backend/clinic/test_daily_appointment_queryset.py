"""Tests for the permission-aware daily appointment queryset helper."""

from django.contrib.auth.models import Permission
from django.db import connection
from django.test.utils import CaptureQueriesContext

from .api.appointment_serializers import DailyAppointmentSerializer
from .selector_test_base import SelectorTestBase
from .selectors import daily_appointments_for

ALL_APPOINTMENT_CODES = [
    "A01",
    "A02",
    "A03",
    "A04",
    "A05",
    "A06",
    "A07",
    "A08",
    "A09",
    "A10",
    "A11",
    "A12",
    "A13",
    "A14",
    "A15",
]


class DailyAppointmentQuerysetTests(SelectorTestBase):
    """Verify visibility, reference annotations, and query efficiency."""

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

    def appointment_codes(self, user):
        return list(
            daily_appointments_for(user).values_list("code", flat=True)
        )

    def test_owner_receives_all_appointments_with_reference_codes(self):
        records = list(daily_appointments_for(self.owner))

        self.assertEqual(
            [record.code for record in records],
            ALL_APPOINTMENT_CODES,
        )
        for record in records:
            with self.subTest(code=record.code):
                self.assertIsNotNone(record.visible_therapist_code)
                self.assertIsNotNone(record.visible_room_code)

    def test_receptionist_receives_all_appointments(self):
        self.assertEqual(
            self.appointment_codes(self.receptionist),
            ALL_APPOINTMENT_CODES,
        )

    def test_ot1_receives_only_own_visible_appointments(self):
        self.assertEqual(
            self.appointment_codes(self.ot1_user),
            ["A01", "A02", "A03", "A04", "A05"],
        )

    def test_ot2_receives_only_own_visible_appointments(self):
        self.assertEqual(
            self.appointment_codes(self.ot2_user),
            ["A06", "A07"],
        )

    def test_anonymous_user_receives_no_appointments(self):
        self.assertEqual(
            list(daily_appointments_for(self.anonymous)),
            [],
        )

    def test_unlinked_ot_receives_no_appointments(self):
        self.assertEqual(
            list(daily_appointments_for(self.ot_unlinked)),
            [],
        )

    def test_owner_receives_visible_therapist_and_room_codes(self):
        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        self.assertEqual(record.visible_therapist_code, "OT1")
        self.assertEqual(record.visible_room_code, "R1")

    def test_removing_view_room_permission_hides_only_room_code(self):
        self.remove_group_permission(
            self.owner_group, "room", "view_room"
        )

        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        self.assertEqual(record.visible_therapist_code, "OT1")
        self.assertIsNone(record.visible_room_code)
        self.assertEqual(
            self.appointment_codes(self.owner),
            ALL_APPOINTMENT_CODES,
        )

    def test_removing_view_therapist_permission_hides_only_therapist_code(self):
        self.remove_group_permission(
            self.owner_group, "therapist", "view_therapist"
        )

        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        self.assertIsNone(record.visible_therapist_code)
        self.assertEqual(record.visible_room_code, "R1")
        self.assertEqual(
            self.appointment_codes(self.owner),
            ALL_APPOINTMENT_CODES,
        )

    def test_removing_both_reference_permissions_hides_both_codes(self):
        self.remove_group_permission(
            self.owner_group, "room", "view_room"
        )
        self.remove_group_permission(
            self.owner_group, "therapist", "view_therapist"
        )

        records = list(daily_appointments_for(self.owner))

        self.assertEqual(
            [record.code for record in records],
            ALL_APPOINTMENT_CODES,
        )
        for record in records:
            with self.subTest(code=record.code):
                self.assertIsNone(record.visible_therapist_code)
                self.assertIsNone(record.visible_room_code)

    def test_direct_room_permission_cannot_restore_room_code(self):
        permission = self.remove_group_permission(
            self.owner_group, "room", "view_room"
        )
        self.assertFalse(
            self.owner.user_permissions.filter(pk=permission.pk).exists()
        )
        self.owner.user_permissions.add(permission)
        self.assertTrue(
            self.owner.user_permissions.filter(pk=permission.pk).exists()
        )

        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        self.assertEqual(record.code, "A01")
        self.assertIsNone(record.visible_room_code)
        self.assertEqual(record.visible_therapist_code, "OT1")

    def test_unrelated_group_therapist_permission_cannot_restore_therapist_code(
        self,
    ):
        permission = self.remove_group_permission(
            self.owner_group, "therapist", "view_therapist"
        )
        self.auditors_group.permissions.add(permission)
        self.owner.groups.add(self.auditors_group)
        self.assertTrue(
            self.owner.groups.filter(pk=self.auditors_group.pk).exists()
        )
        self.assertTrue(
            self.auditors_group.permissions.filter(
                pk=permission.pk
            ).exists()
        )

        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        self.assertEqual(record.code, "A01")
        self.assertIsNone(record.visible_therapist_code)
        self.assertEqual(record.visible_room_code, "R1")

    def test_room_visibility_is_independent_of_site_permission(self):
        self.remove_group_permission(
            self.owner_group, "site", "view_site"
        )
        room_permission = self.get_clinic_permission("room", "view_room")
        self.assertIn(room_permission, self.owner_group.permissions.all())

        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        self.assertEqual(record.visible_room_code, "R1")

    def test_appointment_therapist_not_client_assigned_therapist_is_used(self):
        record = daily_appointments_for(self.owner).get(
            code=self.a08.code
        )

        self.assertEqual(self.c01.assigned_therapist_id, self.ot1.pk)
        self.assertEqual(record.visible_therapist_code, "OT2")
        self.assertNotEqual(record.visible_therapist_code, "OT1")

    def test_authorised_serialized_appointment_reference_codes(self):
        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        data = DailyAppointmentSerializer(record).data

        self.assertEqual(
            set(data),
            {
                "code",
                "start",
                "end",
                "status",
                "client",
                "therapist_code",
                "room_code",
            },
        )
        self.assertEqual(set(data["client"]), {"code", "name"})
        self.assertEqual(data["therapist_code"], "OT1")
        self.assertEqual(data["room_code"], "R1")
        self.assertNotIn("visible_therapist_code", data)
        self.assertNotIn("visible_room_code", data)

    def test_hidden_serialized_appointment_reference_codes_are_null(self):
        self.remove_group_permission(
            self.owner_group, "room", "view_room"
        )
        self.remove_group_permission(
            self.owner_group, "therapist", "view_therapist"
        )
        record = daily_appointments_for(self.owner).get(
            code=self.a01.code
        )

        data = DailyAppointmentSerializer(record).data

        self.assertIn("therapist_code", data)
        self.assertIn("room_code", data)
        self.assertIsNone(data["therapist_code"])
        self.assertIsNone(data["room_code"])
        self.assertEqual(data["code"], "A01")
        self.assertEqual(
            data["client"], {"code": "C01", "name": "Oliver"}
        )
        self.assertNotIn("visible_therapist_code", data)
        self.assertNotIn("visible_room_code", data)

    def test_serializing_evaluated_queryset_uses_zero_additional_queries(self):
        records = list(daily_appointments_for(self.owner))
        self.assertEqual(len(records), 15)

        with self.assertNumQueries(0):
            data = DailyAppointmentSerializer(records, many=True).data

        self.assertEqual(len(data), 15)

    def test_query_count_is_constant_for_one_or_all_appointments(self):
        with CaptureQueriesContext(connection) as single_queries:
            single_records = list(
                daily_appointments_for(self.owner).filter(code="A01")
            )
            single_data = DailyAppointmentSerializer(
                single_records, many=True
            ).data

        with CaptureQueriesContext(connection) as all_queries:
            all_records = list(daily_appointments_for(self.owner))
            all_data = DailyAppointmentSerializer(
                all_records, many=True
            ).data

        self.assertEqual(len(single_records), 1)
        self.assertEqual(len(single_data), 1)
        self.assertEqual(single_data[0]["code"], "A01")
        self.assertEqual(len(all_records), 15)
        self.assertEqual(len(all_data), 15)
        self.assertGreater(len(single_queries), 0)
        self.assertGreater(len(all_queries), 0)
        self.assertEqual(len(all_queries), len(single_queries))
