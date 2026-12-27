"""API tests for effective_role changes within an authenticated session."""

from django.contrib.auth.models import Group
from rest_framework import status

from .models import Therapist
from .roles import Role
from .test_auth_api import PROFILE_FIELDS, AuthApiTestBase


class EffectiveRoleChangeTests(AuthApiTestBase):
    """Verify that Me reflects live business-role changes."""

    def _login_and_assert_initial_profile(self, user):
        login_response = self.login_ok(self.client, user.username)

        self.assertEqual(
            set(login_response.json()), {"user", "csrfToken"}
        )
        self.assert_profile(login_response.json()["user"], user.username)
        csrf_token = login_response.json()["csrfToken"]
        self.assertIsInstance(csrf_token, str)
        self.assertTrue(csrf_token)

        me_response = self.client.get(self.me_url)
        self.assertEqual(me_response.status_code, status.HTTP_200_OK)
        self.assert_profile(me_response.json(), user.username)
        self.assertEqual(
            me_response.json(), login_response.json()["user"]
        )
        return csrf_token

    def _assert_current_profile(
        self,
        user,
        expected_roles,
        expected_therapist_code,
        expected_effective_role,
    ):
        response = self.client.get(self.me_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        profile = response.json()
        self.assertEqual(set(profile), PROFILE_FIELDS)
        self.assertEqual(
            profile,
            {
                "id": user.pk,
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "roles": expected_roles,
                "therapist_code": expected_therapist_code,
                "effective_role": expected_effective_role,
            },
        )

    def _assert_logout_succeeds(self, csrf_token):
        logout_response = self.logout(self.client, csrf_token)
        self.assertEqual(
            logout_response.status_code, status.HTTP_204_NO_CONTENT
        )
        self.assertEqual(
            self.client.get(self.me_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_owner_role_removal_is_reflected_without_relogin(self):
        csrf_token = self._login_and_assert_initial_profile(self.owner)

        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.owner.groups.remove(owner_group)
        self.assertNotIn(owner_group, self.owner.groups.all())

        self._assert_current_profile(self.owner, [], None, None)
        self._assert_logout_succeeds(csrf_token)

    def test_owner_role_restoration_is_reflected_without_relogin(self):
        csrf_token = self._login_and_assert_initial_profile(self.owner)

        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.owner.groups.remove(owner_group)
        self._assert_current_profile(self.owner, [], None, None)

        self.owner.groups.add(owner_group)
        self.assertIn(owner_group, self.owner.groups.all())
        self._assert_current_profile(
            self.owner,
            [Role.OWNER.value],
            None,
            Role.OWNER.value,
        )
        self._assert_logout_succeeds(csrf_token)

    def test_receptionist_to_owner_change_is_reflected_without_relogin(self):
        csrf_token = self._login_and_assert_initial_profile(
            self.receptionist
        )

        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.receptionist.groups.set([owner_group])
        self.assertIn(owner_group, self.receptionist.groups.all())
        self.assertEqual(self.receptionist.groups.count(), 1)

        self._assert_current_profile(
            self.receptionist,
            [Role.OWNER.value],
            None,
            Role.OWNER.value,
        )
        self._assert_logout_succeeds(csrf_token)

    def test_adding_second_business_role_invalidates_effective_role(self):
        csrf_token = self._login_and_assert_initial_profile(self.ot1)

        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.ot1.groups.add(owner_group)
        self.assertIn(owner_group, self.ot1.groups.all())

        self._assert_current_profile(
            self.ot1,
            sorted([Role.OWNER.value, Role.OT.value]),
            "OT1",
            None,
        )
        self._assert_logout_succeeds(csrf_token)

    def test_removing_conflicting_role_restores_effective_role(self):
        csrf_token = self._login_and_assert_initial_profile(self.ot1)

        owner_group = Group.objects.get(name=Role.OWNER.value)
        self.ot1.groups.add(owner_group)
        self._assert_current_profile(
            self.ot1,
            sorted([Role.OWNER.value, Role.OT.value]),
            "OT1",
            None,
        )

        self.ot1.groups.remove(owner_group)
        self.assertNotIn(owner_group, self.ot1.groups.all())
        self._assert_current_profile(
            self.ot1, [Role.OT.value], "OT1", Role.OT.value
        )
        self._assert_logout_succeeds(csrf_token)

    def test_unlinking_therapist_invalidates_ot_effective_role(self):
        csrf_token = self._login_and_assert_initial_profile(self.ot1)

        self.therapist_ot1.user = None
        self.therapist_ot1.save(update_fields=["user"])
        self.assertIsNone(self.therapist_ot1.user_id)

        self.therapist_ot1.refresh_from_db()
        self.assertIsNotNone(self.therapist_ot1.pk)
        self.assertIsNone(self.therapist_ot1.user_id)

        self._assert_current_profile(
            self.ot1, [Role.OT.value], None, None
        )
        self._assert_logout_succeeds(csrf_token)

    def test_relinking_therapist_restores_ot_effective_role(self):
        csrf_token = self._login_and_assert_initial_profile(self.ot1)

        self.therapist_ot1.user = None
        self.therapist_ot1.save(update_fields=["user"])
        self._assert_current_profile(
            self.ot1, [Role.OT.value], None, None
        )

        self.therapist_ot1.user = self.ot1
        self.therapist_ot1.save(update_fields=["user"])

        refreshed = Therapist.objects.get(pk=self.therapist_ot1.pk)
        self.assertEqual(refreshed.user_id, self.ot1.pk)

        self._assert_current_profile(
            self.ot1, [Role.OT.value], "OT1", Role.OT.value
        )
        self._assert_logout_succeeds(csrf_token)

    def test_ot_to_receptionist_preserves_linked_therapist_code(self):
        csrf_token = self._login_and_assert_initial_profile(self.ot1)

        receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        self.ot1.groups.set([receptionist_group])
        self.assertEqual(self.ot1.groups.count(), 1)
        self.assertIn(receptionist_group, self.ot1.groups.all())

        self._assert_current_profile(
            self.ot1,
            [Role.RECEPTIONIST.value],
            "OT1",
            Role.RECEPTIONIST.value,
        )
        self._assert_logout_succeeds(csrf_token)

    def test_adding_unrelated_group_does_not_change_effective_role(self):
        csrf_token = self._login_and_assert_initial_profile(self.ot1)

        auditors_group = Group.objects.get(name="Auditors")
        self.ot1.groups.add(auditors_group)
        self.assertIn(auditors_group, self.ot1.groups.all())
        self.assertIn(
            Group.objects.get(name=Role.OT.value), self.ot1.groups.all()
        )

        self._assert_current_profile(
            self.ot1, [Role.OT.value], "OT1", Role.OT.value
        )
        self._assert_logout_succeeds(csrf_token)

    def test_account_deactivation_denies_existing_authenticated_session(self):
        self._login_and_assert_initial_profile(self.ot1)

        self.ot1.is_active = False
        self.ot1.save(update_fields=["is_active"])

        for _ in range(2):
            response = self.client.get(self.me_url)
            self.assertEqual(
                response.status_code, status.HTTP_403_FORBIDDEN
            )
            profile = response.json()
            for field in (
                "id",
                "username",
                "roles",
                "therapist_code",
                "effective_role",
            ):
                self.assertNotIn(field, profile)
