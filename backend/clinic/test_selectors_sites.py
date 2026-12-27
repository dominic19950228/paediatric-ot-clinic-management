"""Regression tests for the visible_sites_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import Site
from .selector_test_base import SelectorTestBase
from .selectors import visible_sites_for

User = get_user_model()

_SITE_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="site",
    codename="view_site",
)


class SiteVisibilityTests(SelectorTestBase):
    """Verify Site visibility rules for every user fixture."""

    def _assert_visible_sites(self, user, expected_sites):
        result = visible_sites_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, Site)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [site.pk for site in expected_sites],
        )

    def _remove_site_permission(self, group):
        permission = Permission.objects.get(**_SITE_PERMISSION)
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)
        self.assertNotIn(permission, group.permissions.all())
        return permission

    def test_owner_can_view_all_sites(self):
        self._assert_visible_sites(self.owner, [self.s1, self.s2])

    def test_receptionist_can_view_all_sites(self):
        self._assert_visible_sites(self.receptionist, [self.s1, self.s2])

    def test_ot1_can_view_all_sites(self):
        self._assert_visible_sites(self.ot1_user, [self.s1, self.s2])

    def test_ot2_can_view_all_sites(self):
        self._assert_visible_sites(self.ot2_user, [self.s1, self.s2])

    def test_unlinked_ot_cannot_view_sites(self):
        self._assert_visible_sites(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_sites(self):
        self._assert_visible_sites(self.inactive_ot, [])

    def test_user_without_role_cannot_view_sites(self):
        self._assert_visible_sites(self.no_role, [])

    def test_unknown_role_cannot_view_sites(self):
        self._assert_visible_sites(self.unknown_only, [])

    def test_multiple_roles_cannot_view_sites(self):
        self._assert_visible_sites(self.multi_role, [])

    def test_superuser_cannot_view_sites(self):
        self._assert_visible_sites(self.superuser, [])

    def test_anonymous_user_cannot_view_sites(self):
        self._assert_visible_sites(self.anonymous, [])

    def test_none_user_cannot_view_sites(self):
        self._assert_visible_sites(None, [])

    def test_unsaved_user_cannot_view_sites(self):
        unsaved_user = User(username="selector-unsaved-site")
        self._assert_visible_sites(unsaved_user, [])

    def test_owner_requires_view_site(self):
        self._remove_site_permission(self.owner_group)
        self._assert_visible_sites(self.owner, [])

    def test_receptionist_requires_view_site(self):
        self._remove_site_permission(self.receptionist_group)
        self._assert_visible_sites(self.receptionist, [])

    def test_ot_requires_view_site(self):
        self._remove_site_permission(self.ot_group)
        self._assert_visible_sites(self.ot1_user, [])

    def test_direct_site_permission_cannot_replace_ot_group_permission(self):
        permission = self._remove_site_permission(self.ot_group)
        self.assertNotIn(permission, self.ot1_user.user_permissions.all())
        self.ot1_user.user_permissions.add(permission)
        self.assertIn(permission, self.ot1_user.user_permissions.all())
        self.assertNotIn(permission, self.ot_group.permissions.all())

        self._assert_visible_sites(self.ot1_user, [])

    def test_unrelated_group_site_permission_cannot_replace_ot_group_permission(
        self,
    ):
        permission = self._remove_site_permission(self.ot_group)
        self.assertNotIn(permission, self.auditors_group.permissions.all())
        self.auditors_group.permissions.add(permission)
        self.ot1_user.groups.add(self.auditors_group)
        self.assertIn(self.ot_group, self.ot1_user.groups.all())
        self.assertIn(self.auditors_group, self.ot1_user.groups.all())
        self.assertIn(permission, self.auditors_group.permissions.all())
        self.assertNotIn(permission, self.ot_group.permissions.all())

        self._assert_visible_sites(self.ot1_user, [])
