"""Regression tests for the visible_rooms_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import Room
from .selector_test_base import SelectorTestBase
from .selectors import visible_rooms_for

User = get_user_model()

_ROOM_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="room",
    codename="view_room",
)
_SITE_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="site",
    codename="view_site",
)


class RoomVisibilityTests(SelectorTestBase):
    """Verify Room visibility rules for every user fixture."""

    def _assert_visible_rooms(self, user, expected_rooms):
        result = visible_rooms_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, Room)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [room.pk for room in expected_rooms],
        )

    def _remove_room_permission(self, group):
        permission = Permission.objects.get(**_ROOM_PERMISSION)
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)
        self.assertNotIn(permission, group.permissions.all())
        return permission

    def test_owner_can_view_all_rooms(self):
        self._assert_visible_rooms(
            self.owner, [self.r1, self.r2, self.r3]
        )

    def test_receptionist_can_view_all_rooms(self):
        self._assert_visible_rooms(
            self.receptionist, [self.r1, self.r2, self.r3]
        )

    def test_ot1_can_view_all_rooms(self):
        self._assert_visible_rooms(
            self.ot1_user, [self.r1, self.r2, self.r3]
        )

    def test_ot2_can_view_all_rooms(self):
        self._assert_visible_rooms(
            self.ot2_user, [self.r1, self.r2, self.r3]
        )

    def test_unlinked_ot_cannot_view_rooms(self):
        self._assert_visible_rooms(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_rooms(self):
        self._assert_visible_rooms(self.inactive_ot, [])

    def test_user_without_role_cannot_view_rooms(self):
        self._assert_visible_rooms(self.no_role, [])

    def test_unknown_role_cannot_view_rooms(self):
        self._assert_visible_rooms(self.unknown_only, [])

    def test_multiple_roles_cannot_view_rooms(self):
        self._assert_visible_rooms(self.multi_role, [])

    def test_superuser_cannot_view_rooms(self):
        self._assert_visible_rooms(self.superuser, [])

    def test_anonymous_user_cannot_view_rooms(self):
        self._assert_visible_rooms(self.anonymous, [])

    def test_none_user_cannot_view_rooms(self):
        self._assert_visible_rooms(None, [])

    def test_unsaved_user_cannot_view_rooms(self):
        unsaved_user = User(username="selector-unsaved-room")
        self._assert_visible_rooms(unsaved_user, [])

    def test_owner_requires_view_room(self):
        self._remove_room_permission(self.owner_group)
        self._assert_visible_rooms(self.owner, [])

    def test_receptionist_requires_view_room(self):
        self._remove_room_permission(self.receptionist_group)
        self._assert_visible_rooms(self.receptionist, [])

    def test_ot_requires_view_room(self):
        self._remove_room_permission(self.ot_group)
        self._assert_visible_rooms(self.ot1_user, [])

    def test_direct_room_permission_cannot_replace_ot_group_permission(self):
        permission = self._remove_room_permission(self.ot_group)
        self.assertNotIn(permission, self.ot1_user.user_permissions.all())
        self.ot1_user.user_permissions.add(permission)
        self.assertIn(permission, self.ot1_user.user_permissions.all())
        self.assertNotIn(permission, self.ot_group.permissions.all())

        self._assert_visible_rooms(self.ot1_user, [])

    def test_unrelated_group_room_permission_cannot_replace_ot_group_permission(
        self,
    ):
        permission = self._remove_room_permission(self.ot_group)
        self.assertNotIn(permission, self.auditors_group.permissions.all())
        self.auditors_group.permissions.add(permission)
        self.ot1_user.groups.add(self.auditors_group)
        self.assertIn(self.ot_group, self.ot1_user.groups.all())
        self.assertIn(self.auditors_group, self.ot1_user.groups.all())
        self.assertIn(permission, self.auditors_group.permissions.all())
        self.assertNotIn(permission, self.ot_group.permissions.all())

        self._assert_visible_rooms(self.ot1_user, [])

    def test_ot_can_view_rooms_without_view_site(self):
        site_permission = Permission.objects.get(**_SITE_PERMISSION)
        room_permission = Permission.objects.get(**_ROOM_PERMISSION)
        self.assertIn(site_permission, self.ot_group.permissions.all())
        self.assertIn(room_permission, self.ot_group.permissions.all())

        self.ot_group.permissions.remove(site_permission)
        self.assertNotIn(site_permission, self.ot_group.permissions.all())
        self.assertIn(room_permission, self.ot_group.permissions.all())

        self._assert_visible_rooms(
            self.ot1_user, [self.r1, self.r2, self.r3]
        )
