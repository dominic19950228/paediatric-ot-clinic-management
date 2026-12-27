"""Regression tests for the visible_waitlist_entries_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import WaitlistEntry
from .selector_test_base import SelectorTestBase
from .selectors import visible_waitlist_entries_for

User = get_user_model()

_WAITLISTENTRY_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="waitlistentry",
    codename="view_waitlistentry",
)
_CLIENT_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="client",
    codename="view_client",
)


class WaitlistVisibilityTests(SelectorTestBase):
    """Verify WaitlistEntry visibility rules for every user fixture."""

    def _assert_visible_waitlist_entries(self, user, expected_entries):
        result = visible_waitlist_entries_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, WaitlistEntry)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [entry.pk for entry in expected_entries],
        )

    def _remove_group_permission(self, group, permission_lookup):
        permission = Permission.objects.get(**permission_lookup)
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)

    def test_owner_can_view_all_waitlist_entries(self):
        self._assert_visible_waitlist_entries(
            self.owner,
            [self.w01, self.w02, self.w03, self.w04,
             self.w05, self.w06, self.w07, self.w08],
        )

    def test_receptionist_can_view_all_waitlist_entries(self):
        self._assert_visible_waitlist_entries(
            self.receptionist,
            [self.w01, self.w02, self.w03, self.w04,
             self.w05, self.w06, self.w07, self.w08],
        )

    def test_ot1_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.ot1_user, [])

    def test_ot2_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.ot2_user, [])

    def test_unlinked_ot_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.inactive_ot, [])

    def test_user_without_role_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.no_role, [])

    def test_unknown_role_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.unknown_only, [])

    def test_multiple_roles_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.multi_role, [])

    def test_superuser_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.superuser, [])

    def test_anonymous_user_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(self.anonymous, [])

    def test_none_user_cannot_view_waitlist_entries(self):
        self._assert_visible_waitlist_entries(None, [])

    def test_unsaved_user_cannot_view_waitlist_entries(self):
        unsaved_user = User(username="selector-unsaved-waitlist")
        self._assert_visible_waitlist_entries(unsaved_user, [])

    def test_owner_requires_view_waitlistentry(self):
        self._remove_group_permission(
            self.owner_group, _WAITLISTENTRY_PERMISSION
        )
        self._assert_visible_waitlist_entries(self.owner, [])

    def test_owner_requires_view_client(self):
        self._remove_group_permission(self.owner_group, _CLIENT_PERMISSION)
        self._assert_visible_waitlist_entries(self.owner, [])

    def test_receptionist_requires_view_waitlistentry(self):
        self._remove_group_permission(
            self.receptionist_group, _WAITLISTENTRY_PERMISSION
        )
        self._assert_visible_waitlist_entries(self.receptionist, [])

    def test_receptionist_requires_view_client(self):
        self._remove_group_permission(
            self.receptionist_group, _CLIENT_PERMISSION
        )
        self._assert_visible_waitlist_entries(self.receptionist, [])

    def test_ot_denied_even_with_group_waitlist_permission(self):
        permission = Permission.objects.get(**_WAITLISTENTRY_PERMISSION)
        self.assertNotIn(permission, self.ot_group.permissions.all())
        self.ot_group.permissions.add(permission)
        self.assertIn(permission, self.ot_group.permissions.all())

        self._assert_visible_waitlist_entries(self.ot1_user, [])

    def test_ot_denied_even_with_direct_waitlist_permission(self):
        permission = Permission.objects.get(**_WAITLISTENTRY_PERMISSION)
        self.assertNotIn(permission, self.ot1_user.user_permissions.all())
        self.ot1_user.user_permissions.add(permission)
        self.assertIn(permission, self.ot1_user.user_permissions.all())

        self._assert_visible_waitlist_entries(self.ot1_user, [])
