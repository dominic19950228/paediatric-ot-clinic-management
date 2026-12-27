"""Regression tests for the visible_therapists_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import Therapist
from .selector_test_base import SelectorTestBase
from .selectors import visible_therapists_for

User = get_user_model()

_THERAPIST_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="therapist",
    codename="view_therapist",
)
_CLIENT_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="client",
    codename="view_client",
)


class TherapistVisibilityTests(SelectorTestBase):
    """Verify Therapist visibility rules for every user fixture."""

    def _assert_visible_therapists(self, user, expected_therapists):
        result = visible_therapists_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, Therapist)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [therapist.pk for therapist in expected_therapists],
        )

    def _remove_therapist_permission(self, group):
        permission = Permission.objects.get(**_THERAPIST_PERMISSION)
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)
        self.assertNotIn(permission, group.permissions.all())
        return permission

    def test_owner_can_view_all_therapists(self):
        self._assert_visible_therapists(
            self.owner, [self.ot1, self.ot2, self.ot3, self.ot4]
        )

    def test_receptionist_can_view_all_therapists(self):
        self._assert_visible_therapists(
            self.receptionist, [self.ot1, self.ot2, self.ot3, self.ot4]
        )

    def test_ot1_can_view_all_therapists(self):
        self._assert_visible_therapists(
            self.ot1_user, [self.ot1, self.ot2, self.ot3, self.ot4]
        )

    def test_ot2_can_view_all_therapists(self):
        self._assert_visible_therapists(
            self.ot2_user, [self.ot1, self.ot2, self.ot3, self.ot4]
        )

    def test_unlinked_ot_cannot_view_therapists(self):
        self._assert_visible_therapists(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_therapists(self):
        self._assert_visible_therapists(self.inactive_ot, [])

    def test_user_without_role_cannot_view_therapists(self):
        self._assert_visible_therapists(self.no_role, [])

    def test_unknown_role_cannot_view_therapists(self):
        self._assert_visible_therapists(self.unknown_only, [])

    def test_multiple_roles_cannot_view_therapists(self):
        self._assert_visible_therapists(self.multi_role, [])

    def test_superuser_cannot_view_therapists(self):
        self._assert_visible_therapists(self.superuser, [])

    def test_anonymous_user_cannot_view_therapists(self):
        self._assert_visible_therapists(self.anonymous, [])

    def test_none_user_cannot_view_therapists(self):
        self._assert_visible_therapists(None, [])

    def test_unsaved_user_cannot_view_therapists(self):
        unsaved_user = User(username="selector-unsaved-therapist")
        self._assert_visible_therapists(unsaved_user, [])

    def test_owner_requires_view_therapist(self):
        self._remove_therapist_permission(self.owner_group)
        self._assert_visible_therapists(self.owner, [])

    def test_receptionist_requires_view_therapist(self):
        self._remove_therapist_permission(self.receptionist_group)
        self._assert_visible_therapists(self.receptionist, [])

    def test_ot_requires_view_therapist(self):
        self._remove_therapist_permission(self.ot_group)
        self._assert_visible_therapists(self.ot1_user, [])

    def test_direct_therapist_permission_cannot_replace_ot_group_permission(
        self,
    ):
        permission = self._remove_therapist_permission(self.ot_group)
        self.assertNotIn(permission, self.ot1_user.user_permissions.all())
        self.ot1_user.user_permissions.add(permission)
        self.assertIn(permission, self.ot1_user.user_permissions.all())
        self.assertNotIn(permission, self.ot_group.permissions.all())

        self._assert_visible_therapists(self.ot1_user, [])

    def test_unrelated_group_therapist_permission_cannot_replace_ot_group_permission(
        self,
    ):
        permission = self._remove_therapist_permission(self.ot_group)
        self.assertNotIn(permission, self.auditors_group.permissions.all())
        self.auditors_group.permissions.add(permission)
        self.ot1_user.groups.add(self.auditors_group)
        self.assertIn(self.ot_group, self.ot1_user.groups.all())
        self.assertIn(self.auditors_group, self.ot1_user.groups.all())
        self.assertIn(permission, self.auditors_group.permissions.all())
        self.assertNotIn(permission, self.ot_group.permissions.all())

        self._assert_visible_therapists(self.ot1_user, [])

    def test_ot_can_view_therapists_without_view_client(self):
        client_permission = Permission.objects.get(**_CLIENT_PERMISSION)
        therapist_permission = Permission.objects.get(
            **_THERAPIST_PERMISSION
        )
        self.assertIn(client_permission, self.ot_group.permissions.all())
        self.assertIn(therapist_permission, self.ot_group.permissions.all())

        self.ot_group.permissions.remove(client_permission)
        self.assertNotIn(client_permission, self.ot_group.permissions.all())
        self.assertIn(therapist_permission, self.ot_group.permissions.all())

        self._assert_visible_therapists(
            self.ot1_user, [self.ot1, self.ot2, self.ot3, self.ot4]
        )
