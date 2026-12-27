"""API contract tests for the effective_role profile field."""

from django.contrib.auth.models import Group, Permission
from rest_framework import status

from .roles import Role
from .test_auth_api import PROFILE_FIELDS, AuthApiTestBase


class EffectiveRoleContractTests(AuthApiTestBase):
    """Verify effective_role across additional account configurations."""

    def _assert_effective_role_contract(
        self,
        user,
        expected_roles,
        expected_therapist_code,
        expected_effective_role,
    ):
        login_response = self.login_ok(self.client, user.username)

        self.assertEqual(
            set(login_response.json()), {"user", "csrfToken"}
        )
        csrf_token = login_response.json()["csrfToken"]
        self.assertIsInstance(csrf_token, str)
        self.assertTrue(csrf_token)

        expected_profile = {
            "id": user.pk,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "roles": expected_roles,
            "therapist_code": expected_therapist_code,
            "effective_role": expected_effective_role,
        }

        login_profile = login_response.json()["user"]
        self.assertEqual(set(login_profile), PROFILE_FIELDS)
        self.assertEqual(login_profile, expected_profile)

        me_response = self.client.get(self.me_url)
        self.assertEqual(me_response.status_code, status.HTTP_200_OK)
        me_profile = me_response.json()
        self.assertEqual(set(me_profile), PROFILE_FIELDS)
        self.assertEqual(me_profile, expected_profile)
        self.assertEqual(me_profile, login_profile)

        logout_response = self.logout(self.client, csrf_token)
        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unlinked_ot_has_no_effective_role(self):
        ot_group = Group.objects.get(name=Role.OT.value)
        self.no_roles.groups.add(ot_group)
        self.assertIn(ot_group, self.no_roles.groups.all())

        self._assert_effective_role_contract(
            self.no_roles,
            [Role.OT.value],
            None,
            None,
        )

    def test_unknown_group_has_no_effective_role(self):
        auditors_group = Group.objects.get(name="Auditors")
        self.no_roles.groups.add(auditors_group)

        self._assert_effective_role_contract(
            self.no_roles, [], None, None
        )

    def test_superuser_has_no_effective_role(self):
        self.no_roles.is_staff = True
        self.no_roles.is_superuser = True
        self.no_roles.save(
            update_fields=["is_staff", "is_superuser"]
        )

        self._assert_effective_role_contract(
            self.no_roles, [], None, None
        )

    def test_superuser_with_owner_group_has_no_effective_role(self):
        self.owner.is_staff = True
        self.owner.is_superuser = True
        self.owner.save(
            update_fields=["is_staff", "is_superuser"]
        )
        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.assertIn(owner_group, self.owner.groups.all())

        self._assert_effective_role_contract(
            self.owner,
            [Role.OWNER.value],
            None,
            None,
        )

    def test_staff_owner_retains_owner_effective_role(self):
        self.owner.is_staff = True
        self.owner.save(update_fields=["is_staff"])
        self.assertFalse(self.owner.is_superuser)

        self._assert_effective_role_contract(
            self.owner,
            [Role.OWNER.value],
            None,
            Role.OWNER.value,
        )

    def test_staff_ot_retains_ot_effective_role(self):
        self.ot1.is_staff = True
        self.ot1.save(update_fields=["is_staff"])
        self.assertFalse(self.ot1.is_superuser)

        self._assert_effective_role_contract(
            self.ot1,
            [Role.OT.value],
            "OT1",
            Role.OT.value,
        )

    def test_owner_with_unrelated_group_retains_owner_role(self):
        auditors_group = Group.objects.get(name="Auditors")
        self.owner.groups.add(auditors_group)

        self._assert_effective_role_contract(
            self.owner,
            [Role.OWNER.value],
            None,
            Role.OWNER.value,
        )

    def test_ot_with_unrelated_group_retains_ot_role(self):
        auditors_group = Group.objects.get(name="Auditors")
        self.ot1.groups.add(auditors_group)

        self._assert_effective_role_contract(
            self.ot1,
            [Role.OT.value],
            "OT1",
            Role.OT.value,
        )

    def test_direct_model_permission_does_not_grant_effective_role(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="client",
            codename="view_client",
        )
        self.assertNotIn(
            permission, self.no_roles.user_permissions.all()
        )
        self.no_roles.user_permissions.add(permission)
        self.assertIn(permission, self.no_roles.user_permissions.all())
        self.assertEqual(self.no_roles.groups.count(), 0)

        self._assert_effective_role_contract(
            self.no_roles, [], None, None
        )

    def test_ot_retains_effective_role_without_view_client(self):
        ot_group = Group.objects.get(name=Role.OT.value)
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="client",
            codename="view_client",
        )
        self.assertIn(permission, ot_group.permissions.all())
        ot_group.permissions.remove(permission)
        self.assertNotIn(permission, ot_group.permissions.all())

        self._assert_effective_role_contract(
            self.ot1,
            [Role.OT.value],
            "OT1",
            Role.OT.value,
        )

    def test_multiple_roles_with_therapist_has_no_effective_role(self):
        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.ot1.groups.add(owner_group)

        self._assert_effective_role_contract(
            self.ot1,
            sorted([Role.OWNER.value, Role.OT.value]),
            "OT1",
            None,
        )

    def test_login_rejects_client_supplied_effective_role(self):
        token = self.csrf_token(self.client)
        response = self.client.post(
            self.login_url,
            {
                "username": self.ot1.username,
                "password": self.passwords[self.ot1.username],
                "effective_role": Role.OWNER.value,
            },
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("user", response.json())
        self.assertNotIn("csrfToken", response.json())
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        ot_group = Group.objects.get(name=Role.OT.value)
        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.assertIn(ot_group, self.ot1.groups.all())
        self.assertNotIn(owner_group, self.ot1.groups.all())
