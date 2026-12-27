"""Regression tests for the visible_appointments_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import Appointment
from .selector_test_base import SelectorTestBase
from .selectors import visible_appointments_for

User = get_user_model()

_APPOINTMENT_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="appointment",
    codename="view_appointment",
)
_CLIENT_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="client",
    codename="view_client",
)


class AppointmentVisibilityTests(SelectorTestBase):
    """Verify Appointment visibility rules for every user fixture."""

    def _assert_visible_appointments(self, user, expected_appointments):
        result = visible_appointments_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, Appointment)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [appointment.pk for appointment in expected_appointments],
        )

    def _remove_group_permission(self, group, permission_lookup):
        permission = Permission.objects.get(**permission_lookup)
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)

    def test_owner_can_view_all_appointments(self):
        self._assert_visible_appointments(
            self.owner,
            [
                self.a01,
                self.a02,
                self.a03,
                self.a04,
                self.a05,
                self.a06,
                self.a07,
                self.a08,
                self.a09,
                self.a10,
                self.a11,
                self.a12,
                self.a13,
                self.a14,
                self.a15,
            ],
        )

    def test_receptionist_can_view_all_appointments(self):
        self._assert_visible_appointments(
            self.receptionist,
            [
                self.a01,
                self.a02,
                self.a03,
                self.a04,
                self.a05,
                self.a06,
                self.a07,
                self.a08,
                self.a09,
                self.a10,
                self.a11,
                self.a12,
                self.a13,
                self.a14,
                self.a15,
            ],
        )

    def test_ot1_can_view_only_own_appointments_for_visible_clients(self):
        self._assert_visible_appointments(
            self.ot1_user,
            [self.a01, self.a02, self.a03, self.a04, self.a05],
        )

    def test_ot2_can_view_only_own_appointments_for_visible_clients(self):
        self._assert_visible_appointments(
            self.ot2_user, [self.a06, self.a07]
        )

    def test_unlinked_ot_cannot_view_appointments(self):
        self._assert_visible_appointments(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_appointments(self):
        self._assert_visible_appointments(self.inactive_ot, [])

    def test_user_without_role_cannot_view_appointments(self):
        self._assert_visible_appointments(self.no_role, [])

    def test_unknown_role_cannot_view_appointments(self):
        self._assert_visible_appointments(self.unknown_only, [])

    def test_multiple_roles_cannot_view_appointments(self):
        self._assert_visible_appointments(self.multi_role, [])

    def test_superuser_cannot_view_appointments(self):
        self._assert_visible_appointments(self.superuser, [])

    def test_anonymous_user_cannot_view_appointments(self):
        self._assert_visible_appointments(self.anonymous, [])

    def test_none_user_cannot_view_appointments(self):
        self._assert_visible_appointments(None, [])

    def test_unsaved_user_cannot_view_appointments(self):
        unsaved_user = User(username="selector-unsaved-appointment")
        self._assert_visible_appointments(unsaved_user, [])

    def test_owner_requires_view_appointment(self):
        self._remove_group_permission(
            self.owner_group, _APPOINTMENT_PERMISSION
        )
        self._assert_visible_appointments(self.owner, [])

    def test_owner_requires_view_client(self):
        self._remove_group_permission(self.owner_group, _CLIENT_PERMISSION)
        self._assert_visible_appointments(self.owner, [])

    def test_receptionist_requires_view_appointment(self):
        self._remove_group_permission(
            self.receptionist_group, _APPOINTMENT_PERMISSION
        )
        self._assert_visible_appointments(self.receptionist, [])

    def test_receptionist_requires_view_client(self):
        self._remove_group_permission(
            self.receptionist_group, _CLIENT_PERMISSION
        )
        self._assert_visible_appointments(self.receptionist, [])

    def test_ot_requires_view_appointment(self):
        self._remove_group_permission(
            self.ot_group, _APPOINTMENT_PERMISSION
        )
        self._assert_visible_appointments(self.ot1_user, [])

    def test_ot_requires_view_client(self):
        self._remove_group_permission(self.ot_group, _CLIENT_PERMISSION)
        self._assert_visible_appointments(self.ot1_user, [])
