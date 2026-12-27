"""Regression tests for the visible_guardians_for selector."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import QuerySet

from .models import Guardian
from .selector_test_base import SelectorTestBase
from .selectors import visible_guardians_for

User = get_user_model()


class GuardianVisibilityTests(SelectorTestBase):
    """Verify Guardian visibility rules for every user fixture."""

    def _assert_visible_guardians(self, user, expected_guardians):
        result = visible_guardians_for(user)
        self.assertIsInstance(result, QuerySet)
        self.assertIs(result.model, Guardian)
        self.assertCountEqual(
            result.values_list("pk", flat=True),
            [guardian.pk for guardian in expected_guardians],
        )

    def test_owner_can_view_all_guardians(self):
        self._assert_visible_guardians(
            self.owner,
            [
                self.g01,
                self.g02,
                self.g03,
                self.g04,
                self.g05,
                self.g06,
                self.g07,
                self.g08,
                self.g09,
                self.g10,
            ],
        )

    def test_receptionist_can_view_all_guardians(self):
        self._assert_visible_guardians(
            self.receptionist,
            [
                self.g01,
                self.g02,
                self.g03,
                self.g04,
                self.g05,
                self.g06,
                self.g07,
                self.g08,
                self.g09,
                self.g10,
            ],
        )

    def test_ot1_can_view_only_guardians_of_visible_clients(self):
        self._assert_visible_guardians(
            self.ot1_user, [self.g01, self.g02, self.g03]
        )

    def test_ot2_can_view_only_guardians_of_visible_clients(self):
        self._assert_visible_guardians(
            self.ot2_user, [self.g01, self.g02, self.g04]
        )

    def test_unlinked_ot_cannot_view_guardians(self):
        self._assert_visible_guardians(self.ot_unlinked, [])

    def test_inactive_ot_cannot_view_guardians(self):
        self._assert_visible_guardians(self.inactive_ot, [])

    def test_user_without_role_cannot_view_guardians(self):
        self._assert_visible_guardians(self.no_role, [])

    def test_unknown_role_cannot_view_guardians(self):
        self._assert_visible_guardians(self.unknown_only, [])

    def test_multiple_roles_cannot_view_guardians(self):
        self._assert_visible_guardians(self.multi_role, [])

    def test_superuser_cannot_view_guardians(self):
        self._assert_visible_guardians(self.superuser, [])

    def test_anonymous_user_cannot_view_guardians(self):
        self._assert_visible_guardians(self.anonymous, [])

    def test_none_user_cannot_view_guardians(self):
        self._assert_visible_guardians(None, [])

    def test_unsaved_user_cannot_view_guardians(self):
        unsaved_user = User(username="selector-unsaved-guardian")
        self._assert_visible_guardians(unsaved_user, [])

    def test_owner_without_view_guardian_cannot_view_guardians(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="guardian",
            codename="view_guardian",
        )
        self.assertIn(permission, self.owner_group.permissions.all())
        self.owner_group.permissions.remove(permission)

        self._assert_visible_guardians(self.owner, [])

    def test_receptionist_without_view_guardian_cannot_view_guardians(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="guardian",
            codename="view_guardian",
        )
        self.assertIn(permission, self.receptionist_group.permissions.all())
        self.receptionist_group.permissions.remove(permission)

        self._assert_visible_guardians(self.receptionist, [])

    def test_ot_without_view_guardian_cannot_view_guardians(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="guardian",
            codename="view_guardian",
        )
        self.assertIn(permission, self.ot_group.permissions.all())
        self.ot_group.permissions.remove(permission)

        self._assert_visible_guardians(self.ot1_user, [])

    def test_ot_without_view_clientguardian_cannot_view_guardians(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="clientguardian",
            codename="view_clientguardian",
        )
        self.assertIn(permission, self.ot_group.permissions.all())
        self.ot_group.permissions.remove(permission)

        self._assert_visible_guardians(self.ot1_user, [])

    def test_ot_without_view_client_cannot_view_guardians(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="client",
            codename="view_client",
        )
        self.assertIn(permission, self.ot_group.permissions.all())
        self.ot_group.permissions.remove(permission)

        self._assert_visible_guardians(self.ot1_user, [])
