"""Regression tests for the visible_clients_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import Client
from .selector_test_base import SelectorTestBase
from .selectors import visible_clients_for

User = get_user_model()


class ClientVisibilityTests(SelectorTestBase):
    """Verify Client visibility rules for every user fixture."""

    def _assert_visible_clients(self, user, expected_clients):
        result = visible_clients_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, Client)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [client.pk for client in expected_clients],
        )

    def test_owner_can_view_all_clients(self):
        self._assert_visible_clients(
            self.owner,
            [
                self.c01,
                self.c02,
                self.c03,
                self.c04,
                self.c05,
                self.c06,
                self.c07,
                self.c08,
                self.c09,
                self.c10,
            ],
        )

    def test_receptionist_can_view_all_clients(self):
        self._assert_visible_clients(
            self.receptionist,
            [
                self.c01,
                self.c02,
                self.c03,
                self.c04,
                self.c05,
                self.c06,
                self.c07,
                self.c08,
                self.c09,
                self.c10,
            ],
        )

    def test_ot1_can_view_only_assigned_active_clients(self):
        self._assert_visible_clients(self.ot1_user, [self.c01, self.c02])

    def test_ot2_can_view_only_assigned_active_clients(self):
        self._assert_visible_clients(self.ot2_user, [self.c03, self.c04])

    def test_unlinked_ot_cannot_view_clients(self):
        self._assert_visible_clients(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_clients(self):
        self._assert_visible_clients(self.inactive_ot, [])

    def test_user_without_role_cannot_view_clients(self):
        self._assert_visible_clients(self.no_role, [])

    def test_unknown_role_cannot_view_clients(self):
        self._assert_visible_clients(self.unknown_only, [])

    def test_multiple_roles_cannot_view_clients(self):
        self._assert_visible_clients(self.multi_role, [])

    def test_superuser_cannot_view_clients(self):
        self._assert_visible_clients(self.superuser, [])

    def test_anonymous_user_cannot_view_clients(self):
        self._assert_visible_clients(self.anonymous, [])

    def test_none_user_cannot_view_clients(self):
        self._assert_visible_clients(None, [])

    def test_unsaved_user_cannot_view_clients(self):
        unsaved_user = User(username="selector-unsaved")
        self._assert_visible_clients(unsaved_user, [])

    def test_owner_without_group_permission_cannot_view_clients(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="client",
            codename="view_client",
        )
        self.assertIn(permission, self.owner_group.permissions.all())
        self.owner_group.permissions.remove(permission)

        self._assert_visible_clients(self.owner, [])

    def test_ot_without_group_permission_cannot_view_clients(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="client",
            codename="view_client",
        )
        self.assertIn(permission, self.ot_group.permissions.all())
        self.ot_group.permissions.remove(permission)

        self._assert_visible_clients(self.ot1_user, [])
