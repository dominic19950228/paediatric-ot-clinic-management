"""Tests for clinic workspace access permission eligibility."""

from django.contrib.auth.models import AnonymousUser, Group
from rest_framework.test import APIRequestFactory

from .models import Therapist
from .roles import Role
from .test_auth_api import AuthApiTestBase


class ClinicWorkspacePermissionTests(AuthApiTestBase):
    """Verify eligibility rules for HasClinicWorkspaceAccess."""

    def has_workspace_access(self, user):
        from clinic.api.permissions import HasClinicWorkspaceAccess

        request = APIRequestFactory().get("/api/v1/appointments/")
        request.user = user
        permission = HasClinicWorkspaceAccess()
        return permission.has_permission(request, view=None)

    def test_active_owner_is_allowed(self):
        result = self.has_workspace_access(self.owner)

        self.assertIs(result, True)

    def test_active_receptionist_is_allowed(self):
        result = self.has_workspace_access(self.receptionist)

        self.assertIs(result, True)

    def test_active_ot_with_linked_therapist_is_allowed(self):
        self.assertTrue(Therapist.objects.filter(user=self.ot1).exists())

        result = self.has_workspace_access(self.ot1)

        self.assertIs(result, True)

    def test_second_active_ot_with_linked_therapist_is_allowed(self):
        self.assertTrue(Therapist.objects.filter(user=self.ot2).exists())

        result = self.has_workspace_access(self.ot2)

        self.assertIs(result, True)

    def test_owner_with_unrelated_group_is_allowed(self):
        auditors_group = Group.objects.get(name="Auditors")
        self.owner.groups.add(auditors_group)

        result = self.has_workspace_access(self.owner)

        self.assertIs(result, True)

    def test_active_staff_owner_is_allowed(self):
        self.owner.is_staff = True
        self.owner.save(update_fields=["is_staff"])
        self.assertFalse(self.owner.is_superuser)

        result = self.has_workspace_access(self.owner)

        self.assertIs(result, True)

    def test_anonymous_user_is_denied(self):
        result = self.has_workspace_access(AnonymousUser())

        self.assertIs(result, False)

    def test_user_without_business_role_is_denied(self):
        result = self.has_workspace_access(self.no_roles)

        self.assertIs(result, False)

    def test_user_with_only_unrelated_group_is_denied(self):
        auditors_group = Group.objects.get(name="Auditors")
        self.no_roles.groups.add(auditors_group)

        result = self.has_workspace_access(self.no_roles)

        self.assertIs(result, False)

    def test_user_with_multiple_business_roles_is_denied(self):
        result = self.has_workspace_access(self.multi)

        self.assertIs(result, False)

    def test_ot_without_linked_therapist_is_denied(self):
        ot_group = Group.objects.get(name=Role.OT.value)
        self.no_roles.groups.add(ot_group)
        self.assertTrue(self.no_roles.groups.filter(pk=ot_group.pk).exists())
        self.assertFalse(Therapist.objects.filter(user=self.no_roles).exists())

        result = self.has_workspace_access(self.no_roles)

        self.assertIs(result, False)

    def test_inactive_owner_is_denied(self):
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])

        result = self.has_workspace_access(self.owner)

        self.assertIs(result, False)

    def test_inactive_ot_with_linked_therapist_is_denied(self):
        self.assertTrue(Therapist.objects.filter(user=self.ot1).exists())
        self.ot1.is_active = False
        self.ot1.save(update_fields=["is_active"])

        result = self.has_workspace_access(self.ot1)

        self.assertIs(result, False)

    def test_superuser_with_owner_group_is_denied(self):
        self.owner.is_staff = True
        self.owner.is_superuser = True
        self.owner.save(update_fields=["is_staff", "is_superuser"])

        result = self.has_workspace_access(self.owner)

        self.assertIs(result, False)

    def test_superuser_without_business_role_is_denied(self):
        self.no_roles.is_staff = True
        self.no_roles.is_superuser = True
        self.no_roles.save(update_fields=["is_staff", "is_superuser"])

        result = self.has_workspace_access(self.no_roles)

        self.assertIs(result, False)

    def test_staff_user_without_business_role_is_denied(self):
        self.no_roles.is_staff = True
        self.no_roles.save(update_fields=["is_staff"])
        self.assertFalse(self.no_roles.is_superuser)

        result = self.has_workspace_access(self.no_roles)

        self.assertIs(result, False)
