"""Tests for daily appointment endpoint permission eligibility."""

from django.contrib.auth.models import AnonymousUser, Group, Permission
from rest_framework.test import APIRequestFactory

from .api.permissions import HasDailyAppointmentReadAccess
from .models import Appointment, Therapist
from .roles import Role
from .test_auth_api import AuthApiTestBase


class DailyAppointmentPermissionTests(AuthApiTestBase):
    """Verify HasDailyAppointmentReadAccess against role and Group grants."""

    def has_daily_read_access(self, user):
        request = APIRequestFactory().get("/api/v1/appointments/")
        request.user = user
        permission = HasDailyAppointmentReadAccess()
        return permission.has_permission(request, view=None)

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

    def test_owner_is_allowed(self):
        result = self.has_daily_read_access(self.owner)

        self.assertIs(result, True)

    def test_receptionist_is_allowed(self):
        result = self.has_daily_read_access(self.receptionist)

        self.assertIs(result, True)

    def test_linked_ot_is_allowed(self):
        self.assertTrue(Therapist.objects.filter(user=self.ot1).exists())

        result = self.has_daily_read_access(self.ot1)

        self.assertIs(result, True)

    def test_linked_ot_without_appointments_is_allowed(self):
        self.assertTrue(Therapist.objects.filter(user=self.ot2).exists())
        self.assertFalse(
            Appointment.objects.filter(therapist__user=self.ot2).exists()
        )

        result = self.has_daily_read_access(self.ot2)

        self.assertIs(result, True)

    def test_missing_optional_reference_permissions_are_allowed(self):
        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.remove_group_permission(owner_group, "room", "view_room")
        self.remove_group_permission(
            owner_group, "therapist", "view_therapist"
        )

        result = self.has_daily_read_access(self.owner)

        self.assertIs(result, True)

    def test_missing_unrelated_permissions_are_allowed(self):
        receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        self.remove_group_permission(
            receptionist_group, "guardian", "view_guardian"
        )
        self.remove_group_permission(
            receptionist_group, "waitlistentry", "view_waitlistentry"
        )

        result = self.has_daily_read_access(self.receptionist)

        self.assertIs(result, True)

    def test_missing_view_appointment_permission_is_denied(self):
        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.remove_group_permission(
            owner_group, "appointment", "view_appointment"
        )

        result = self.has_daily_read_access(self.owner)

        self.assertIs(result, False)

    def test_missing_view_client_permission_is_denied(self):
        receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        self.remove_group_permission(
            receptionist_group, "client", "view_client"
        )

        result = self.has_daily_read_access(self.receptionist)

        self.assertIs(result, False)

    def test_missing_both_required_permissions_is_denied(self):
        ot_group = Group.objects.get(name=Role.OT.value)
        self.remove_group_permission(
            ot_group, "appointment", "view_appointment"
        )
        self.remove_group_permission(ot_group, "client", "view_client")

        result = self.has_daily_read_access(self.ot1)

        self.assertIs(result, False)

    def test_direct_user_permission_cannot_restore_access(self):
        owner_group = Group.objects.get(name=Role.OWNER.value)
        permission = self.remove_group_permission(
            owner_group, "appointment", "view_appointment"
        )
        self.owner.user_permissions.add(permission)
        self.assertTrue(
            self.owner.user_permissions.filter(pk=permission.pk).exists()
        )

        result = self.has_daily_read_access(self.owner)

        self.assertIs(result, False)

    def test_unrelated_group_permission_cannot_restore_access(self):
        receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        self.remove_group_permission(
            receptionist_group, "client", "view_client"
        )
        permission = self.get_clinic_permission("client", "view_client")
        auditors_group = Group.objects.get(name="Auditors")
        auditors_group.permissions.add(permission)
        self.receptionist.groups.add(auditors_group)
        self.assertTrue(
            self.receptionist.groups.filter(pk=auditors_group.pk).exists()
        )
        self.assertTrue(
            auditors_group.permissions.filter(pk=permission.pk).exists()
        )

        result = self.has_daily_read_access(self.receptionist)

        self.assertIs(result, False)

    def test_anonymous_user_is_denied(self):
        result = self.has_daily_read_access(AnonymousUser())

        self.assertIs(result, False)

    def test_user_without_business_role_is_denied(self):
        result = self.has_daily_read_access(self.no_roles)

        self.assertIs(result, False)

    def test_user_with_multiple_business_roles_is_denied(self):
        result = self.has_daily_read_access(self.multi)

        self.assertIs(result, False)

    def test_unlinked_ot_is_denied(self):
        ot_group = Group.objects.get(name=Role.OT.value)
        self.no_roles.groups.add(ot_group)
        self.assertTrue(
            self.no_roles.groups.filter(pk=ot_group.pk).exists()
        )
        self.assertFalse(
            Therapist.objects.filter(user=self.no_roles).exists()
        )

        result = self.has_daily_read_access(self.no_roles)

        self.assertIs(result, False)

    def test_permission_revocation_and_restoration_is_immediate(self):
        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.assertIs(self.has_daily_read_access(self.owner), True)

        permission = self.remove_group_permission(
            owner_group, "appointment", "view_appointment"
        )
        self.assertIs(self.has_daily_read_access(self.owner), False)

        owner_group.permissions.add(permission)
        self.assertIs(self.has_daily_read_access(self.owner), True)
