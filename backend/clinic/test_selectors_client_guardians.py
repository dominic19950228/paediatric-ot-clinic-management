"""Regression tests for the visible_client_guardians_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import ClientGuardian
from .selector_test_base import SelectorTestBase
from .selectors import visible_client_guardians_for

User = get_user_model()

_CLIENTGUARDIAN_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="clientguardian",
    codename="view_clientguardian",
)
_GUARDIAN_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="guardian",
    codename="view_guardian",
)
_CLIENT_PERMISSION = dict(
    content_type__app_label="clinic",
    content_type__model="client",
    codename="view_client",
)


class ClientGuardianVisibilityTests(SelectorTestBase):
    """Verify ClientGuardian visibility rules for every user fixture."""

    def _assert_visible_client_guardians(self, user, expected_links):
        result = visible_client_guardians_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, ClientGuardian)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [link.pk for link in expected_links],
        )

    def _remove_group_permission(self, group, permission_lookup):
        permission = Permission.objects.get(**permission_lookup)
        self.assertIn(permission, group.permissions.all())
        group.permissions.remove(permission)

    def test_owner_can_view_all_client_guardians(self):
        self._assert_visible_client_guardians(
            self.owner,
            [
                self.cg01,
                self.cg02,
                self.cg03,
                self.cg04,
                self.cg05,
                self.cg06,
                self.cg07,
                self.cg08,
                self.cg09,
                self.cg10,
                self.cg11,
                self.cg12,
                self.cg13,
            ],
        )

    def test_receptionist_can_view_all_client_guardians(self):
        self._assert_visible_client_guardians(
            self.receptionist,
            [
                self.cg01,
                self.cg02,
                self.cg03,
                self.cg04,
                self.cg05,
                self.cg06,
                self.cg07,
                self.cg08,
                self.cg09,
                self.cg10,
                self.cg11,
                self.cg12,
                self.cg13,
            ],
        )

    def test_ot1_can_view_only_links_of_visible_clients(self):
        self._assert_visible_client_guardians(
            self.ot1_user,
            [self.cg01, self.cg02, self.cg03, self.cg04],
        )

    def test_ot2_can_view_only_links_of_visible_clients(self):
        self._assert_visible_client_guardians(
            self.ot2_user,
            [self.cg05, self.cg06, self.cg07],
        )

    def test_unlinked_ot_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(self.inactive_ot, [])

    def test_user_without_role_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(self.no_role, [])

    def test_unknown_role_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(self.unknown_only, [])

    def test_multiple_roles_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(self.multi_role, [])

    def test_superuser_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(self.superuser, [])

    def test_anonymous_user_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(self.anonymous, [])

    def test_none_user_cannot_view_client_guardians(self):
        self._assert_visible_client_guardians(None, [])

    def test_unsaved_user_cannot_view_client_guardians(self):
        unsaved_user = User(username="selector-unsaved-clientguardian")
        self._assert_visible_client_guardians(unsaved_user, [])

    def test_owner_requires_view_clientguardian(self):
        self._remove_group_permission(
            self.owner_group, _CLIENTGUARDIAN_PERMISSION
        )
        self._assert_visible_client_guardians(self.owner, [])

    def test_owner_requires_view_guardian(self):
        self._remove_group_permission(self.owner_group, _GUARDIAN_PERMISSION)
        self._assert_visible_client_guardians(self.owner, [])

    def test_owner_requires_view_client(self):
        self._remove_group_permission(self.owner_group, _CLIENT_PERMISSION)
        self._assert_visible_client_guardians(self.owner, [])

    def test_receptionist_requires_view_clientguardian(self):
        self._remove_group_permission(
            self.receptionist_group, _CLIENTGUARDIAN_PERMISSION
        )
        self._assert_visible_client_guardians(self.receptionist, [])

    def test_receptionist_requires_view_guardian(self):
        self._remove_group_permission(
            self.receptionist_group, _GUARDIAN_PERMISSION
        )
        self._assert_visible_client_guardians(self.receptionist, [])

    def test_receptionist_requires_view_client(self):
        self._remove_group_permission(
            self.receptionist_group, _CLIENT_PERMISSION
        )
        self._assert_visible_client_guardians(self.receptionist, [])

    def test_ot_requires_view_clientguardian(self):
        self._remove_group_permission(
            self.ot_group, _CLIENTGUARDIAN_PERMISSION
        )
        self._assert_visible_client_guardians(self.ot1_user, [])

    def test_ot_requires_view_guardian(self):
        self._remove_group_permission(self.ot_group, _GUARDIAN_PERMISSION)
        self._assert_visible_client_guardians(self.ot1_user, [])

    def test_ot_requires_view_client(self):
        self._remove_group_permission(self.ot_group, _CLIENT_PERMISSION)
        self._assert_visible_client_guardians(self.ot1_user, [])
