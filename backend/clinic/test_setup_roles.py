from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.models import Q
from django.db.models.signals import m2m_changed
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from .roles import Role, get_role_permissions

ROLE_PERMISSION_COUNTS = {
    Role.OWNER: 24,
    Role.RECEPTIONIST: 18,
    Role.OT: 9,
}


class SetupRolesCommandTestBase(TestCase):
    maxDiff = None

    def permissions_from_names(self, names):
        names = set(names)
        if not names:
            return []

        query = Q()
        for name in sorted(names):
            app_label, codename = name.split(".", 1)
            query |= Q(
                content_type__app_label=app_label,
                codename=codename,
            )

        permissions = list(
            Permission.objects.filter(query).select_related("content_type")
        )
        resolved_names = {
            f"{permission.content_type.app_label}.{permission.codename}"
            for permission in permissions
        }
        self.assertEqual(resolved_names, names)
        return permissions

    def create_managed_groups(self):
        groups = {}
        for role in Role:
            group = Group.objects.create(name=role.value)
            group.permissions.set(
                self.permissions_from_names(get_role_permissions(role))
            )
            groups[role] = group
        return groups

    def add_permissions(self, group, names):
        group.permissions.add(*self.permissions_from_names(names))

    def remove_permissions(self, group, names):
        group.permissions.remove(*self.permissions_from_names(names))

    def run_roles_command(self, *options):
        stdout = StringIO()
        call_command("setup_roles", *options, stdout=stdout)
        return stdout.getvalue().splitlines()

    def run_roles_command_expecting_error(self, *options):
        stdout = StringIO()
        with self.assertRaises(CommandError) as caught:
            call_command("setup_roles", *options, stdout=stdout)
        return str(caught.exception), stdout.getvalue()

    def group_permission_strings(self, group):
        return {
            f"{app_label}.{codename}"
            for app_label, codename in group.permissions.values_list(
                "content_type__app_label",
                "codename",
            )
        }

    def assert_group_has_role_permissions(self, group, role):
        self.assertEqual(
            self.group_permission_strings(group),
            set(get_role_permissions(role)),
        )

    def assert_managed_groups_match_definitions(self):
        for role in Role:
            with self.subTest(role=role.value):
                group = Group.objects.get(name=role.value)
                self.assert_group_has_role_permissions(group, role)

    def snapshot_groups(self):
        snapshot = {}
        groups = Group.objects.prefetch_related(
            "permissions__content_type"
        ).order_by("pk")
        for group in groups:
            permission_names = tuple(
                sorted(
                    f"{permission.content_type.app_label}.{permission.codename}"
                    for permission in group.permissions.all()
                )
            )
            snapshot[group.name] = (group.pk, permission_names)
        return snapshot

    def group_membership_snapshot(self):
        user_model = get_user_model()
        return set(
            user_model.groups.through.objects.values_list("user_id", "group_id")
        )

    def user_snapshot(self, user):
        return {
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
            "group_ids": tuple(
                sorted(user.groups.values_list("pk", flat=True))
            ),
            "direct_permissions": tuple(
                sorted(
                    f"{app_label}.{codename}"
                    for app_label, codename in user.user_permissions.values_list(
                        "content_type__app_label",
                        "codename",
                    )
                )
            ),
        }

    def refresh_user(self, user):
        return get_user_model().objects.get(pk=user.pk)

    @staticmethod
    def write_queries(captured_queries):
        return [
            query["sql"]
            for query in captured_queries
            if query["sql"].lstrip().upper().startswith(
                ("INSERT", "UPDATE", "DELETE")
            )
        ]

    @staticmethod
    def select_queries(captured_queries):
        return [
            query["sql"]
            for query in captured_queries
            if query["sql"].lstrip().upper().startswith("SELECT")
        ]

    def capture_dry_run_select_queries(self):
        with CaptureQueriesContext(connection) as queries:
            lines = self.run_roles_command("--dry-run")
        return lines, len(self.select_queries(queries))

    def expected_creation_dry_run_lines(self):
        lines = []
        for role in Role:
            permission_names = sorted(get_role_permissions(role))
            lines.append(
                f"{role.value}: would be created, "
                f"{len(permission_names)} permissions"
            )
            lines.extend(
                f"  + {permission_name}"
                for permission_name in permission_names
            )
        return lines


class GroupCreationTests(SetupRolesCommandTestBase):
    def test_creates_exactly_three_managed_groups(self):
        lines = self.run_roles_command()

        self.assertEqual(
            lines,
            [
                "Owner: created, 24 permissions",
                "Receptionist: created, 18 permissions",
                "OT: created, 9 permissions",
            ],
        )
        self.assertEqual(
            set(Group.objects.values_list("name", flat=True)),
            {role.value for role in Role},
        )
        self.assertEqual(Group.objects.count(), 3)

    def test_created_groups_have_exact_expected_permission_sets(self):
        self.run_roles_command()

        for role in Role:
            with self.subTest(role=role.value):
                group = Group.objects.get(name=role.value)
                actual_permissions = self.group_permission_strings(group)
                self.assertEqual(
                    len(actual_permissions),
                    ROLE_PERMISSION_COUNTS[role],
                )
                self.assertEqual(
                    actual_permissions,
                    set(get_role_permissions(role)),
                )

    def test_no_managed_group_receives_delete_permissions(self):
        self.run_roles_command()

        for role in Role:
            with self.subTest(role=role.value):
                group = Group.objects.get(name=role.value)
                delete_permissions = [
                    permission
                    for permission in self.group_permission_strings(group)
                    if permission.split(".", 1)[1].startswith("delete_")
                ]
                self.assertEqual(delete_permissions, [])

    def test_command_does_not_create_users(self):
        users_before = set(
            get_user_model().objects.values_list("pk", flat=True)
        )

        self.run_roles_command()

        users_after = set(
            get_user_model().objects.values_list("pk", flat=True)
        )
        self.assertEqual(users_after, users_before)
        self.assertEqual(get_user_model().objects.count(), 0)


class IdempotencyTests(SetupRolesCommandTestBase):
    def test_second_run_creates_no_duplicates_and_preserves_ids_and_memberships(self):
        permission_count = Permission.objects.count()
        self.run_roles_command()
        after_first_run_permission_count = Permission.objects.count()
        group_ids = dict(Group.objects.values_list("name", "pk"))

        user = get_user_model().objects.create_user(
            username="role-group-member",
            password=None,
        )
        user.groups.add(
            Group.objects.get(name=Role.OWNER.value),
            Group.objects.get(name=Role.OT.value),
        )
        memberships_before = self.group_membership_snapshot()

        lines = self.run_roles_command()

        self.assertEqual(lines, ["Owner: unchanged", "Receptionist: unchanged", "OT: unchanged"])
        self.assertEqual(Group.objects.count(), 3)
        self.assertEqual(
            dict(Group.objects.values_list("name", "pk")),
            group_ids,
        )
        self.assertEqual(Permission.objects.count(), permission_count)
        self.assertEqual(
            Permission.objects.count(),
            after_first_run_permission_count,
        )
        self.assertEqual(
            self.group_membership_snapshot(),
            memberships_before,
        )
        self.assert_managed_groups_match_definitions()

    def test_unchanged_run_performs_no_write_queries(self):
        self.run_roles_command()

        with CaptureQueriesContext(connection) as queries:
            lines = self.run_roles_command()

        self.assertEqual(
            lines,
            ["Owner: unchanged", "Receptionist: unchanged", "OT: unchanged"],
        )
        self.assertEqual(self.write_queries(queries), [])
        self.assert_managed_groups_match_definitions()

    def test_unrelated_groups_and_permissions_are_unchanged(self):
        unrelated = Group.objects.create(name="External Coordinators")
        unrelated_permissions = {
            "auth.view_user",
            "clinic.delete_client",
        }
        self.add_permissions(unrelated, unrelated_permissions)
        user = get_user_model().objects.create_user(
            username="unrelated-group-member",
            password=None,
        )
        user.groups.add(unrelated)
        unrelated_id = unrelated.pk

        self.run_roles_command()
        self.run_roles_command()

        unrelated = Group.objects.get(pk=unrelated_id)
        self.assertEqual(unrelated.name, "External Coordinators")
        self.assertEqual(
            self.group_permission_strings(unrelated),
            unrelated_permissions,
        )
        self.assertEqual(
            set(unrelated.user_set.values_list("pk", flat=True)),
            {user.pk},
        )
        self.assert_managed_groups_match_definitions()


class PermissionSynchronisationTests(SetupRolesCommandTestBase):
    def test_missing_permissions_are_restored(self):
        groups = self.create_managed_groups()
        self.remove_permissions(
            groups[Role.OWNER],
            {"clinic.view_client", "clinic.add_appointment"},
        )
        self.remove_permissions(
            groups[Role.OT],
            {"clinic.view_room"},
        )

        lines = self.run_roles_command()

        self.assertEqual(
            lines,
            [
                "Owner: updated, added=2, removed=0",
                "Receptionist: unchanged",
                "OT: updated, added=1, removed=0",
            ],
        )
        self.assert_managed_groups_match_definitions()

    def test_unexpected_permissions_are_removed(self):
        groups = self.create_managed_groups()
        self.add_permissions(
            groups[Role.OWNER],
            {"clinic.delete_client"},
        )
        self.add_permissions(
            groups[Role.OT],
            {"clinic.add_waitlistentry"},
        )

        lines = self.run_roles_command()

        self.assertEqual(
            lines,
            [
                "Owner: updated, added=0, removed=1",
                "Receptionist: unchanged",
                "OT: updated, added=0, removed=1",
            ],
        )
        self.assert_managed_groups_match_definitions()

    def test_unexpected_auth_and_admin_permissions_are_removed(self):
        groups = self.create_managed_groups()
        self.add_permissions(
            groups[Role.OWNER],
            {"auth.delete_user", "admin.delete_logentry"},
        )
        self.add_permissions(
            groups[Role.RECEPTIONIST],
            {"auth.add_user"},
        )
        self.add_permissions(
            groups[Role.OT],
            {"admin.change_logentry"},
        )

        lines = self.run_roles_command()

        self.assertEqual(
            lines,
            [
                "Owner: updated, added=0, removed=2",
                "Receptionist: updated, added=0, removed=1",
                "OT: updated, added=0, removed=1",
            ],
        )
        for role in Role:
            with self.subTest(role=role.value):
                permissions = self.group_permission_strings(
                    Group.objects.get(name=role.value)
                )
                self.assertFalse(
                    any(
                        permission.startswith(("auth.", "admin."))
                        for permission in permissions
                    )
                )
        self.assert_managed_groups_match_definitions()

    def test_multiple_missing_and_unexpected_permissions_are_corrected_in_one_run(self):
        groups = self.create_managed_groups()
        self.remove_permissions(
            groups[Role.OWNER],
            {"clinic.view_client", "clinic.add_appointment"},
        )
        self.add_permissions(
            groups[Role.OWNER],
            {"clinic.delete_client", "auth.delete_user"},
        )
        self.remove_permissions(
            groups[Role.RECEPTIONIST],
            {"clinic.view_site"},
        )
        self.add_permissions(
            groups[Role.RECEPTIONIST],
            {"admin.add_logentry", "admin.change_logentry"},
        )
        self.remove_permissions(
            groups[Role.OT],
            {"clinic.view_room", "clinic.change_appointment"},
        )
        self.add_permissions(
            groups[Role.OT],
            {"clinic.delete_waitlistentry"},
        )

        lines = self.run_roles_command()

        self.assertEqual(
            lines,
            [
                "Owner: updated, added=2, removed=2",
                "Receptionist: updated, added=1, removed=2",
                "OT: updated, added=2, removed=1",
            ],
        )
        self.assert_managed_groups_match_definitions()

    def test_user_flags_direct_permissions_and_memberships_are_preserved(self):
        groups = self.create_managed_groups()
        user_model = get_user_model()
        staff_user = user_model.objects.create_user(
            username="role-staff-user",
            password=None,
            is_staff=True,
            is_superuser=False,
        )
        admin_user = user_model.objects.create_user(
            username="role-admin-user",
            password=None,
            is_staff=True,
            is_superuser=True,
        )
        regular_user = user_model.objects.create_user(
            username="role-regular-user",
            password=None,
        )
        staff_user.user_permissions.set(
            self.permissions_from_names(
                {"clinic.delete_client", "auth.delete_user"}
            )
        )
        regular_user.user_permissions.set(
            self.permissions_from_names({"admin.delete_logentry"})
        )
        staff_user.groups.add(
            groups[Role.OWNER],
            groups[Role.RECEPTIONIST],
        )
        admin_user.groups.add(groups[Role.OWNER])
        regular_user.groups.add(groups[Role.OT])

        users = [staff_user, admin_user, regular_user]
        snapshots_before = {
            user.pk: self.user_snapshot(user) for user in users
        }
        self.assertEqual(
            len(snapshots_before[staff_user.pk]["direct_permissions"]),
            2,
        )
        self.assertEqual(
            len(snapshots_before[regular_user.pk]["direct_permissions"]),
            1,
        )

        self.remove_permissions(
            groups[Role.OWNER],
            {"clinic.view_client"},
        )
        self.add_permissions(
            groups[Role.OT],
            {"auth.delete_user"},
        )

        self.run_roles_command()

        self.assert_managed_groups_match_definitions()
        for user in users:
            with self.subTest(username=user.username):
                fresh_user = self.refresh_user(user)
                self.assertEqual(
                    self.user_snapshot(fresh_user),
                    snapshots_before[user.pk],
                )


class DryRunTests(SetupRolesCommandTestBase):
    def test_dry_run_reports_missing_groups_without_writes(self):
        permission_count = Permission.objects.count()

        with CaptureQueriesContext(connection) as queries:
            lines = self.run_roles_command("--dry-run")

        self.assertEqual(self.write_queries(queries), [])
        self.assertEqual(Group.objects.count(), 0)
        self.assertEqual(Permission.objects.count(), permission_count)
        self.assertEqual(lines, self.expected_creation_dry_run_lines())

    def test_dry_run_reports_exact_sorted_changes_without_modifying_state(self):
        groups = self.create_managed_groups()
        self.remove_permissions(
            groups[Role.OWNER],
            {"clinic.view_client", "clinic.add_client"},
        )
        self.add_permissions(
            groups[Role.OWNER],
            {"auth.delete_user", "admin.delete_logentry"},
        )

        user = get_user_model().objects.create_user(
            username="dry-run-member",
            password=None,
        )
        user.user_permissions.set(
            self.permissions_from_names({"admin.view_logentry"})
        )
        user.groups.add(groups[Role.RECEPTIONIST])

        groups_before = self.snapshot_groups()
        memberships_before = self.group_membership_snapshot()
        user_before = self.user_snapshot(user)

        with CaptureQueriesContext(connection) as queries:
            lines = self.run_roles_command("--dry-run")

        self.assertEqual(self.write_queries(queries), [])
        self.assertEqual(self.snapshot_groups(), groups_before)
        self.assertEqual(
            self.group_membership_snapshot(),
            memberships_before,
        )
        self.assertEqual(
            self.user_snapshot(self.refresh_user(user)),
            user_before,
        )
        self.assertEqual(
            lines,
            [
                "Owner: would be updated, added=2, removed=2",
                "  + clinic.add_client",
                "  + clinic.view_client",
                "  - admin.delete_logentry",
                "  - auth.delete_user",
                "Receptionist: unchanged",
                "OT: unchanged",
            ],
        )


class ValidationAndRollbackTests(SetupRolesCommandTestBase):
    def test_missing_required_permission_raises_command_error_without_modifications(self):
        groups = self.create_managed_groups()
        self.remove_permissions(
            groups[Role.OWNER],
            {"clinic.view_client"},
        )
        Permission.objects.get(
            content_type__app_label="clinic",
            codename="change_appointment",
        ).delete()
        groups_before = self.snapshot_groups()

        message, output = self.run_roles_command_expecting_error()

        self.assertIn("Missing required permission", message)
        self.assertIn("clinic.change_appointment", message)
        self.assertEqual(output, "")
        self.assertEqual(self.snapshot_groups(), groups_before)
        self.assertFalse(
            Permission.objects.filter(
                content_type__app_label="clinic",
                codename="change_appointment",
            ).exists()
        )
        self.assertEqual(
            set(Group.objects.values_list("name", flat=True)),
            {role.value for role in Role},
        )

    def test_ambiguous_permission_record_raises_command_error_without_modifications(self):
        groups = self.create_managed_groups()
        self.remove_permissions(
            groups[Role.OWNER],
            {"clinic.view_client"},
        )
        site_content_type = ContentType.objects.get(
            app_label="clinic",
            model="site",
        )
        Permission.objects.create(
            content_type=site_content_type,
            codename="view_client",
            name="Ambiguous clinic view client permission",
        )
        groups_before = self.snapshot_groups()

        message, output = self.run_roles_command_expecting_error()

        self.assertIn("Ambiguous permission record", message)
        self.assertIn("clinic.view_client", message)
        self.assertEqual(output, "")
        self.assertEqual(self.snapshot_groups(), groups_before)
        self.assertEqual(
            Permission.objects.filter(
                content_type__app_label="clinic",
                codename="view_client",
            ).count(),
            2,
        )

    def test_permission_with_wrong_content_type_raises_command_error_without_modifications(self):
        groups = self.create_managed_groups()
        self.remove_permissions(
            groups[Role.OWNER],
            {"clinic.view_room"},
        )
        view_client_permission = Permission.objects.get(
            content_type__app_label="clinic",
            content_type__model="client",
            codename="view_client",
        )
        site_content_type = ContentType.objects.get(
            app_label="clinic",
            model="site",
        )
        view_client_permission.content_type = site_content_type
        view_client_permission.save(update_fields=["content_type"])
        groups_before = self.snapshot_groups()

        message, output = self.run_roles_command_expecting_error()

        self.assertIn("do not match the expected content type", message)
        self.assertIn("clinic.view_client", message)
        self.assertEqual(output, "")
        self.assertEqual(self.snapshot_groups(), groups_before)
        view_client_permission.refresh_from_db()
        self.assertEqual(
            view_client_permission.content_type_id,
            site_content_type.pk,
        )

    def test_failure_during_final_group_sync_rolls_back_earlier_changes(self):
        groups = self.create_managed_groups()
        owner = groups[Role.OWNER]
        ot = groups[Role.OT]
        self.remove_permissions(owner, {"clinic.view_client"})
        self.add_permissions(owner, {"clinic.delete_client"})
        self.remove_permissions(ot, {"clinic.view_appointment"})

        user = get_user_model().objects.create_user(
            username="rollback-member",
            password=None,
        )
        user.user_permissions.set(
            self.permissions_from_names({"auth.delete_user"})
        )
        user.groups.add(owner)
        groups_before = self.snapshot_groups()
        memberships_before = self.group_membership_snapshot()
        user_before = self.user_snapshot(user)
        triggered_assignments = []

        def fail_on_final_group_add(
            sender,
            instance,
            action,
            reverse,
            model,
            pk_set,
            **kwargs,
        ):
            if (
                action == "pre_add"
                and not reverse
                and instance.name == Role.OT.value
            ):
                triggered_assignments.append(tuple(sorted(pk_set)))
                raise RuntimeError(
                    "Forced final group permission assignment failure"
                )

        stdout = StringIO()
        m2m_changed.connect(
            fail_on_final_group_add,
            sender=Group.permissions.through,
            weak=False,
        )
        try:
            with self.assertRaisesRegex(
                RuntimeError,
                "Forced final group permission assignment failure",
            ):
                call_command("setup_roles", stdout=stdout)
        finally:
            m2m_changed.disconnect(
                fail_on_final_group_add,
                sender=Group.permissions.through,
            )

        self.assertEqual(len(triggered_assignments), 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(self.snapshot_groups(), groups_before)
        self.assertEqual(
            self.group_membership_snapshot(),
            memberships_before,
        )
        self.assertEqual(
            self.user_snapshot(self.refresh_user(user)),
            user_before,
        )

        owner_permissions = self.group_permission_strings(
            Group.objects.get(pk=owner.pk)
        )
        self.assertNotIn("clinic.view_client", owner_permissions)
        self.assertIn("clinic.delete_client", owner_permissions)
        ot_permissions = self.group_permission_strings(
            Group.objects.get(pk=ot.pk)
        )
        self.assertNotIn("clinic.view_appointment", ot_permissions)


class PerformanceTests(SetupRolesCommandTestBase):
    def test_dry_run_select_query_count_does_not_grow_with_unexpected_permissions(self):
        groups = self.create_managed_groups()
        owner = groups[Role.OWNER]
        initial_extras = {"auth.delete_user"}
        additional_extras = {
            "auth.add_user",
            "auth.change_user",
            "admin.add_logentry",
            "admin.change_logentry",
            "admin.delete_logentry",
        }
        self.assertTrue(
            initial_extras.isdisjoint(additional_extras)
        )
        self.add_permissions(owner, initial_extras)

        single_run_lines, single_select_count = (
            self.capture_dry_run_select_queries()
        )
        self.assertEqual(
            single_run_lines[0],
            "Owner: would be updated, added=0, removed=1",
        )
        self.assertEqual(
            single_run_lines[-2:],
            ["Receptionist: unchanged", "OT: unchanged"],
        )

        self.add_permissions(owner, additional_extras)
        many_run_lines, many_select_count = (
            self.capture_dry_run_select_queries()
        )
        self.assertEqual(
            many_run_lines[0],
            "Owner: would be updated, added=0, removed=6",
        )
        self.assertEqual(len(many_run_lines), 9)
        self.assertEqual(
            many_run_lines[-2:],
            ["Receptionist: unchanged", "OT: unchanged"],
        )
        self.assertEqual(many_select_count, single_select_count)
