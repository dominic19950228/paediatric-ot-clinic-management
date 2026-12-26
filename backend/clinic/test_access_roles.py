"""Regression tests for clinic.access.resolve_business_role."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.db import connection

from .access import resolve_business_role
from .roles import Role


class BusinessRoleResolutionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()

        cls.owner_group = Group.objects.create(name=Role.OWNER.value)
        cls.receptionist_group = Group.objects.create(
            name=Role.RECEPTIONIST.value
        )
        cls.ot_group = Group.objects.create(name=Role.OT.value)
        cls.auditors_group = Group.objects.create(name="Auditors")
        cls.external_group = Group.objects.create(name="External")
        cls.unknown_group = Group.objects.create(name="Unknown")

        def make_user(username, **kwargs):
            return user_model.objects.create_user(
                username=username, password=None, **kwargs
            )

        cls.owner = make_user("role-owner")
        cls.owner.groups.add(cls.owner_group)

        cls.receptionist = make_user("role-receptionist")
        cls.receptionist.groups.add(cls.receptionist_group)

        cls.ot = make_user("role-ot")
        cls.ot.groups.add(cls.ot_group)

        cls.multi = make_user("role-multi")
        cls.multi.groups.add(cls.owner_group, cls.ot_group)

        cls.no_groups = make_user("role-no-groups")

        cls.unknown_only = make_user("role-unknown-only")
        cls.unknown_only.groups.add(cls.unknown_group)

        cls.inactive_owner = make_user(
            "role-inactive-owner", is_active=False
        )
        cls.inactive_owner.groups.add(cls.owner_group)

        cls.inactive_receptionist = make_user(
            "role-inactive-receptionist", is_active=False
        )
        cls.inactive_receptionist.groups.add(cls.receptionist_group)

        cls.inactive_ot = make_user(
            "role-inactive-ot", is_active=False
        )
        cls.inactive_ot.groups.add(cls.ot_group)

        cls.superuser_owner = user_model.objects.create_superuser(
            username="role-superuser-owner", password=None
        )
        cls.superuser_owner.groups.add(cls.owner_group)

        cls.superuser_ot = user_model.objects.create_superuser(
            username="role-superuser-ot", password=None
        )
        cls.superuser_ot.groups.add(cls.ot_group)

        cls.staff_ot = make_user("role-staff-ot", is_staff=True)
        cls.staff_ot.groups.add(cls.ot_group)

        cls.staff_no_role = make_user("role-staff-no-role", is_staff=True)

        cls.view_client_permission = Permission.objects.get(
            content_type__app_label="clinic", codename="view_client"
        )

    def test_single_recognised_roles_resolve_to_enum_members(self):
        cases = {
            self.owner.username: Role.OWNER,
            self.receptionist.username: Role.RECEPTIONIST,
            self.ot.username: Role.OT,
        }
        user_model = get_user_model()
        for username, expected in cases.items():
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                resolved = resolve_business_role(user)
                self.assertIsInstance(resolved, Role)
                self.assertIs(resolved, expected)

    def test_ot_without_therapist_profile_still_resolves(self):
        user_model = get_user_model()
        ot = user_model.objects.get(username="role-ot")
        self.assertFalse(hasattr(ot, "therapist_profile"))
        self.assertIs(resolve_business_role(ot), Role.OT)

    def test_ineligible_users_resolve_to_none(self):
        user_model = get_user_model()
        self.assertIsNone(resolve_business_role(None))
        self.assertIsNone(resolve_business_role(AnonymousUser()))

        for username in (
            "role-inactive-owner",
            "role-inactive-receptionist",
            "role-inactive-ot",
        ):
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                self.assertIsNone(resolve_business_role(user))

        superuser = user_model.objects.get(
            username="role-superuser-owner"
        )
        self.assertTrue(superuser.is_superuser)
        self.assertIsNone(resolve_business_role(superuser))

        plain_superuser = user_model.objects.create_superuser(
            username="role-plain-superuser", password=None
        )
        self.assertIsNone(resolve_business_role(plain_superuser))

        superuser_ot = user_model.objects.get(
            username="role-superuser-ot"
        )
        self.assertTrue(superuser_ot.is_superuser)
        self.assertIsNone(resolve_business_role(superuser_ot))

        self.assertIsNone(resolve_business_role(self.no_groups))

    def test_is_staff_does_not_grant_or_remove_business_role(self):
        user_model = get_user_model()

        staff_no_role = user_model.objects.get(
            username="role-staff-no-role"
        )
        self.assertTrue(staff_no_role.is_staff)
        self.assertIsNone(resolve_business_role(staff_no_role))

        staff_ot = user_model.objects.get(username="role-staff-ot")
        self.assertTrue(staff_ot.is_staff)
        self.assertIs(resolve_business_role(staff_ot), Role.OT)

        staff_owner = user_model.objects.create_user(
            username="role-staff-owner",
            password=None,
            is_staff=True,
        )
        staff_owner.groups.add(self.owner_group)
        self.assertIs(resolve_business_role(staff_owner), Role.OWNER)

        plain = user_model.objects.get(username="role-no-groups")
        self.assertFalse(plain.is_staff)
        plain.is_staff = True
        plain.save()
        self.assertIsNone(resolve_business_role(plain))

    def test_unrecognised_groups_are_ignored(self):
        user_model = get_user_model()

        unknown_only = user_model.objects.create_user(
            username="role-many-unknown", password=None
        )
        unknown_only.groups.add(
            self.auditors_group, self.external_group, self.unknown_group
        )
        self.assertIsNone(resolve_business_role(unknown_only))

        self.assertIsNone(
            resolve_business_role(user_model.objects.get(
                username="role-unknown-only"
            ))
        )

        cases = {
            "role-ot-plus-auditors": (
                (self.ot_group, self.auditors_group),
                Role.OT,
            ),
            "role-owner-plus-external": (
                (self.owner_group, self.external_group),
                Role.OWNER,
            ),
            "role-receptionist-plus-unknown": (
                (self.receptionist_group, self.unknown_group),
                Role.RECEPTIONIST,
            ),
        }
        for username, (groups, expected) in cases.items():
            with self.subTest(username=username):
                user = user_model.objects.create_user(
                    username=username, password=None
                )
                user.groups.add(*groups)
                self.assertIs(resolve_business_role(user), expected)

        mixed = user_model.objects.create_user(
            username="role-mixed-groups", password=None
        )
        mixed.groups.add(
            self.ot_group,
            self.auditors_group,
            self.external_group,
            self.unknown_group,
        )
        self.assertIs(resolve_business_role(mixed), Role.OT)

    def test_ambiguous_business_roles_resolve_to_none(self):
        user_model = get_user_model()
        ambiguous_pairs = [
            (self.owner_group, self.ot_group),
            (self.owner_group, self.receptionist_group),
            (self.receptionist_group, self.ot_group),
        ]
        index = 0
        for first, second in ambiguous_pairs:
            for groups in ((first, second), (second, first)):
                with self.subTest(groups=[g.name for g in groups]):
                    user = user_model.objects.create_user(
                        username=f"role-ambiguous-{index}",
                        password=None,
                    )
                    index += 1
                    user.groups.add(*groups)
                    self.assertIsNone(resolve_business_role(user))

        triple = user_model.objects.create_user(
            username="role-ambiguous-triple", password=None
        )
        triple.groups.add(
            self.owner_group,
            self.receptionist_group,
            self.ot_group,
            self.auditors_group,
        )
        self.assertIsNone(resolve_business_role(triple))

        exact_triple = user_model.objects.create_user(
            username="role-ambiguous-exact-triple", password=None
        )
        exact_triple.groups.add(
            self.owner_group,
            self.receptionist_group,
            self.ot_group,
        )
        self.assertIsNone(resolve_business_role(exact_triple))

    def test_group_names_match_case_sensitively(self):
        user_model = get_user_model()
        unrecognised_names = [
            "owner",
            "OWNER",
            "ot",
            "Ot",
            "receptionist",
            "RECEPTIONIST",
            " OT ",
            "Owner ",
            " Receptionist",
        ]
        for index, name in enumerate(unrecognised_names):
            with self.subTest(name=name):
                group = Group.objects.create(name=name)
                user = user_model.objects.create_user(
                    username=f"role-case-{index}",
                    password=None,
                )
                user.groups.add(group)
                self.assertIsNone(resolve_business_role(user))

        exact_plus_variant = user_model.objects.create_user(
            username="role-case-exact-plus-variant", password=None
        )
        exact_plus_variant.groups.add(self.ot_group)
        variant_group = Group.objects.get(name="ot")
        exact_plus_variant.groups.add(variant_group)
        self.assertIs(resolve_business_role(exact_plus_variant), Role.OT)

    def test_direct_permissions_do_not_create_business_roles(self):
        user_model = get_user_model()

        permitted = user_model.objects.create_user(
            username="role-permission-only", password=None
        )
        permitted.user_permissions.add(self.view_client_permission)
        self.assertIsNone(resolve_business_role(permitted))

        ot_with_permission = user_model.objects.get(
            username="role-ot"
        )
        ot_with_permission.user_permissions.add(
            self.view_client_permission
        )
        self.assertIs(resolve_business_role(ot_with_permission), Role.OT)

        unknown_with_permission = user_model.objects.create_user(
            username="role-unknown-with-permission", password=None
        )
        unknown_with_permission.groups.add(self.unknown_group)
        unknown_with_permission.user_permissions.add(
            self.view_client_permission
        )
        self.assertIsNone(
            resolve_business_role(unknown_with_permission)
        )

        self.unknown_group.permissions.add(self.view_client_permission)
        group_permitted = user_model.objects.create_user(
            username="role-group-permission", password=None
        )
        group_permitted.groups.add(self.unknown_group)
        self.assertTrue(group_permitted.has_perm("clinic.view_client"))
        self.assertIsNone(resolve_business_role(group_permitted))

    def test_membership_changes_are_reflected_immediately(self):
        user = get_user_model().objects.create_user(
            username="role-freshness", password=None
        )

        self.assertIsNone(resolve_business_role(user))

        user.groups.add(self.ot_group)
        self.assertIs(resolve_business_role(user), Role.OT)

        user.groups.add(self.owner_group)
        self.assertIsNone(resolve_business_role(user))

        user.groups.remove(self.ot_group)
        self.assertIs(resolve_business_role(user), Role.OWNER)

        user.groups.remove(self.owner_group)
        self.assertIsNone(resolve_business_role(user))

        user.groups.add(self.receptionist_group)
        self.assertIs(resolve_business_role(user), Role.RECEPTIONIST)

        user.groups.set([self.ot_group])
        self.assertIs(resolve_business_role(user), Role.OT)
        user.groups.set([self.receptionist_group])
        self.assertIs(resolve_business_role(user), Role.RECEPTIONIST)

        user.groups.clear()
        self.assertIsNone(resolve_business_role(user))

        user.groups.add(self.ot_group)
        first = resolve_business_role(user)
        second = resolve_business_role(user)
        self.assertIs(first, Role.OT)
        self.assertIs(second, Role.OT)

    def test_stale_prefetched_groups_do_not_hide_membership_changes(self):
        user_model = get_user_model()
        user = user_model.objects.create_user(
            username="role-prefetch", password=None
        )
        user.groups.add(self.ot_group)

        prefetched = user_model.objects.prefetch_related(
            "groups"
        ).get(pk=user.pk)
        self.assertIs(resolve_business_role(prefetched), Role.OT)

        other = user_model.objects.get(pk=user.pk)
        other.groups.remove(self.ot_group)
        other.groups.add(self.owner_group)

        self.assertIs(resolve_business_role(prefetched), Role.OWNER)

    def test_none_and_anonymous_require_zero_queries(self):
        with self.assertNumQueries(0):
            self.assertIsNone(resolve_business_role(None))
        with self.assertNumQueries(0):
            self.assertIsNone(resolve_business_role(AnonymousUser()))

    def test_ineligible_users_require_zero_queries(self):
        user_model = get_user_model()
        inactive = user_model.objects.get(username="role-inactive-owner")
        inactive_receptionist = user_model.objects.get(
            username="role-inactive-receptionist"
        )
        inactive_ot = user_model.objects.get(username="role-inactive-ot")
        superuser = user_model.objects.get(
            username="role-superuser-owner"
        )
        superuser_ot = user_model.objects.get(
            username="role-superuser-ot"
        )
        for user in (
            inactive,
            inactive_receptionist,
            inactive_ot,
            superuser,
            superuser_ot,
        ):
            with self.subTest(username=user.username):
                with self.assertNumQueries(0):
                    self.assertIsNone(resolve_business_role(user))

    def test_eligible_users_require_at_most_one_query(self):
        user_model = get_user_model()
        cases = {
            "role-owner": Role.OWNER,
            "role-receptionist": Role.RECEPTIONIST,
            "role-ot": Role.OT,
            "role-no-groups": None,
            "role-multi": None,
        }
        for username, expected in cases.items():
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                with CaptureQueriesContext(connection) as queries:
                    result = resolve_business_role(user)
                self.assertLessEqual(len(queries), 1)
                self.assertIs(result, expected)

        mixed = user_model.objects.create_user(
            username="role-query-mixed", password=None
        )
        mixed.groups.add(
            self.ot_group, self.auditors_group, self.unknown_group
        )
        with CaptureQueriesContext(connection) as queries:
            result = resolve_business_role(mixed)
        self.assertLessEqual(len(queries), 1)
        self.assertIs(result, Role.OT)
