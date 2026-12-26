"""Security, conflict and rollback tests for setup_demo_users."""

import getpass
import secrets
import warnings
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.models.signals import pre_save
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from .models import Appointment, Client, Therapist
from .roles import Role
from .test_setup_demo_users import (
    EXPECTED_ACCOUNT_DETAILS,
    EXPECTED_CREATED_OUTPUT,
    EXPECTED_USERNAMES,
    FAST_PASSWORD_HASHERS,
    DemoUsersCommandTestBase,
    InteractiveStdin,
)


class DemoUsersSecurityTestBase(DemoUsersCommandTestBase):
    def invoke_expecting_error(
        self,
        pattern,
        *options,
        stdin,
        password_side_effect,
    ):
        stdout = StringIO()
        stderr = StringIO()
        with (
            patch("sys.stdin", stdin),
            patch(
                "getpass.getpass",
                side_effect=password_side_effect,
            ) as mocked,
            CaptureQueriesContext(connection) as queries,
        ):
            with self.assertRaisesRegex(CommandError, pattern) as caught:
                call_command(
                    "setup_demo_users",
                    *options,
                    stdout=stdout,
                    stderr=stderr,
                )
        return {
            "message": str(caught.exception),
            "stdout": stdout.getvalue(),
            "stderr": stderr.getvalue(),
            "mocked": mocked,
            "queries": queries,
        }

    def assert_command_rejected_before_input_or_writes(self, pattern, *options):
        result = self.invoke_expecting_error(
            pattern,
            *options,
            stdin=InteractiveStdin(),
            password_side_effect=AssertionError(
                "Passwords must not be requested"
            ),
        )
        self.assertEqual(result["mocked"].call_count, 0)
        self.assertEqual(self.write_queries(result["queries"]), [])
        return result

    @classmethod
    def run_with_password_sequence(cls, responses, *options):
        stdout = StringIO()
        stderr = StringIO()
        with (
            patch("sys.stdin", InteractiveStdin()),
            patch(
                "getpass.getpass",
                side_effect=list(responses),
            ) as mocked,
        ):
            call_command(
                "setup_demo_users",
                *options,
                stdout=stdout,
                stderr=stderr,
            )
        return stdout.getvalue().splitlines(), stderr.getvalue(), mocked

    def all_user_state(self):
        return {
            user.pk: self.user_state(user)
            for user in get_user_model().objects.all()
        }

    @staticmethod
    def group_permission_state():
        return {
            group.name: (
                group.pk,
                tuple(
                    sorted(
                        f"{permission.content_type.app_label}."
                        f"{permission.codename}"
                        for permission in group.permissions.all()
                    )
                ),
            )
            for group in Group.objects.prefetch_related(
                "permissions__content_type"
            ).order_by("name")
        }

    @staticmethod
    def client_state():
        return {
            client.pk: (
                client.code,
                client.name,
                client.dob,
                client.status,
                client.assigned_therapist_id,
            )
            for client in Client.objects.order_by("pk")
        }

    @staticmethod
    def appointment_state():
        return {
            appointment.pk: (
                appointment.code,
                appointment.client_id,
                appointment.therapist_id,
                appointment.room_id,
                appointment.start,
                appointment.end,
                appointment.status,
            )
            for appointment in Appointment.objects.order_by("pk")
        }

    def create_demo_user(
        self,
        username,
        *,
        email=None,
        first_name=None,
        last_name=None,
        group_name=None,
        extra_group_names=(),
        is_active=True,
        is_staff=False,
        is_superuser=False,
        direct_permissions=(),
    ):
        details = EXPECTED_ACCOUNT_DETAILS[username]
        user = get_user_model().objects.create_user(
            username=username,
            email=details["email"] if email is None else email,
            first_name=(
                details["first_name"] if first_name is None else first_name
            ),
            last_name=details["last_name"] if last_name is None else last_name,
            password=self.passwords[username],
            is_active=is_active,
            is_staff=is_staff,
            is_superuser=is_superuser,
        )
        role_name = details["group"].value if group_name is None else group_name
        user.groups.add(Group.objects.get(name=role_name))
        for extra_group_name in extra_group_names:
            user.groups.add(Group.objects.get(name=extra_group_name))
        if direct_permissions:
            user.user_permissions.add(*direct_permissions)
        return user

    def assert_conflict_rejected(self, pattern):
        users_before = self.all_user_state()
        groups_before = self.group_permission_state()
        therapists_before = self.therapist_state()
        clients_before = self.client_state()
        appointments_before = self.appointment_state()

        result = self.assert_command_rejected_before_input_or_writes(pattern)

        self.assertEqual(self.all_user_state(), users_before)
        self.assertEqual(self.group_permission_state(), groups_before)
        self.assertEqual(self.therapist_state(), therapists_before)
        self.assertEqual(self.client_state(), clients_before)
        self.assertEqual(self.appointment_state(), appointments_before)
        return result


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class DevelopmentProtectionTests(DemoUsersSecurityTestBase):
    def test_debug_false_rejects_normal_execution(self):
        with override_settings(DEBUG=False):
            result = self.assert_command_rejected_before_input_or_writes(
                "DEBUG is False"
            )
        self.assertIn("setup_demo_users is disabled", result["message"])
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(Therapist.objects.count(), 1)

    def test_debug_false_rejects_dry_run_execution(self):
        with override_settings(DEBUG=False):
            result = self.assert_command_rejected_before_input_or_writes(
                "DEBUG is False",
                "--dry-run",
            )
        self.assertIn("setup_demo_users is disabled", result["message"])
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(Therapist.objects.count(), 1)

    def test_missing_required_business_groups_are_rejected(self):
        role_names = [role.value for role in Role]
        Group.objects.filter(name__in=role_names).delete()

        result = self.assert_command_rejected_before_input_or_writes(
            "Missing required business group.*setup_roles"
        )

        self.assertIn("Owner", result["message"])
        self.assertIn("Receptionist", result["message"])
        self.assertIn("OT", result["message"])
        self.assertEqual(
            Group.objects.filter(name__in=role_names).count(),
            0,
        )
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_missing_expected_group_permissions_are_rejected(self):
        group = Group.objects.get(name=Role.OWNER.value)
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            codename="view_client",
        )
        group.permissions.remove(permission)

        result = self.assert_command_rejected_before_input_or_writes(
            "permissions do not match.*setup_roles"
        )

        self.assertIn("Owner", result["message"])
        group = Group.objects.get(name=Role.OWNER.value)
        self.assertFalse(group.permissions.filter(pk=permission.pk).exists())
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_unexpected_group_permissions_are_rejected(self):
        group = Group.objects.get(name=Role.OT.value)
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            codename="delete_client",
        )
        group.permissions.add(permission)

        result = self.assert_command_rejected_before_input_or_writes(
            "permissions do not match.*setup_roles"
        )

        self.assertIn("OT", result["message"])
        group = Group.objects.get(name=Role.OT.value)
        self.assertTrue(group.permissions.filter(pk=permission.pk).exists())
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_missing_ot1_therapist_is_rejected(self):
        Appointment.objects.all().delete()
        Client.objects.all().delete()
        Therapist.objects.all().delete()

        result = self.assert_command_rejected_before_input_or_writes(
            "Required therapist 'OT1' does not exist.*seed_demo"
        )

        self.assertFalse(Therapist.objects.exists())
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(result["stdout"], "")
        self.assertEqual(result["stderr"], "")


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class TerminalSecurityTests(DemoUsersSecurityTestBase):
    def test_missing_closed_and_non_interactive_stdin_are_rejected(self):
        closed_stdin = StringIO()
        closed_stdin.close()
        scenarios = (
            ("missing", None),
            ("closed", closed_stdin),
            ("non-interactive", StringIO()),
        )

        for label, stdin in scenarios:
            with self.subTest(stdin=label):
                result = self.invoke_expecting_error(
                    "interactive terminal",
                    stdin=stdin,
                    password_side_effect=AssertionError(
                        "Passwords must not be requested"
                    ),
                )
                self.assertEqual(result["mocked"].call_count, 0)
                self.assertEqual(self.write_queries(result["queries"]), [])

        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(Therapist.objects.count(), 1)

    def test_getpass_warning_becomes_command_error_and_filters_are_restored(self):
        sensitive_detail = self.generate_password()
        filters_before = list(warnings.filters)

        def warn_then_fail(prompt=""):
            warnings.warn(
                f"fallback detail {sensitive_detail}",
                getpass.GetPassWarning,
            )
            return self.passwords["demo_owner"]

        result = self.invoke_expecting_error(
            "Secure password input is unavailable",
            stdin=InteractiveStdin(),
            password_side_effect=warn_then_fail,
        )

        self.assertEqual(warnings.filters, filters_before)
        self.assertEqual(result["mocked"].call_count, 1)
        self.assertEqual(self.write_queries(result["queries"]), [])
        self.assertNotIn(sensitive_detail, result["message"])
        self.assertNotIn(
            sensitive_detail,
            result["stdout"] + result["stderr"],
        )
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_password_input_exceptions_are_safe_and_leave_database_unchanged(self):
        exceptions = (
            (EOFError, "cancelled or unavailable"),
            (KeyboardInterrupt, "cancelled or unavailable"),
            (OSError, "Password input is unavailable"),
        )

        for exception_type, pattern in exceptions:
            with self.subTest(exception=exception_type.__name__):
                sensitive_detail = self.generate_password()
                exception = exception_type(sensitive_detail)
                result = self.invoke_expecting_error(
                    pattern,
                    stdin=InteractiveStdin(),
                    password_side_effect=exception,
                )
                self.assertEqual(result["mocked"].call_count, 1)
                self.assertEqual(self.write_queries(result["queries"]), [])
                self.assertNotIn(sensitive_detail, result["message"])
                self.assertNotIn(
                    sensitive_detail,
                    result["stdout"] + result["stderr"],
                )

        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(Therapist.objects.count(), 1)

    def test_interrupted_confirmation_creates_no_partial_accounts(self):
        sensitive_detail = self.generate_password()
        responses = [
            self.passwords["demo_owner"],
            KeyboardInterrupt(sensitive_detail),
        ]

        result = self.invoke_expecting_error(
            "cancelled or unavailable",
            stdin=InteractiveStdin(),
            password_side_effect=responses,
        )

        self.assertEqual(result["mocked"].call_count, 2)
        self.assertEqual(self.write_queries(result["queries"]), [])
        self.assertNotIn(sensitive_detail, result["message"])
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(Therapist.objects.count(), 1)
        self.assertIsNone(Therapist.objects.get(code="OT1").user_id)
        self.assertEqual(Client.objects.count(), 1)
        self.assertEqual(Appointment.objects.count(), 1)


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class PasswordValidationSecurityTests(DemoUsersSecurityTestBase):
    def test_empty_mismatched_and_weak_passwords_retry_until_valid(self):
        owner_password = self.passwords["demo_owner"]
        mismatch = self.generate_password()
        while mismatch == owner_password:
            mismatch = self.generate_password()
        weak_password = secrets.token_hex(2)

        responses = [
            "",
            owner_password,
            mismatch,
            weak_password,
            weak_password,
            owner_password,
            owner_password,
        ]
        for username in EXPECTED_USERNAMES[1:]:
            responses.extend([self.passwords[username]] * 2)

        output, stderr, mocked = self.run_with_password_sequence(responses)

        self.assertEqual(output, EXPECTED_CREATED_OUTPUT)
        self.assertEqual(mocked.call_count, 13)
        stderr_lines = stderr.splitlines()
        self.assertIn(
            "Password cannot be empty. Please try again.",
            stderr_lines,
        )
        self.assertIn(
            "Passwords do not match. Please try again.",
            stderr_lines,
        )
        self.assertIn(
            "Password for demo_owner does not meet the configured "
            "password requirements. Please try again.",
            stderr_lines,
        )

        user_model = get_user_model()
        self.assertEqual(user_model.objects.count(), 4)
        for username in EXPECTED_USERNAMES:
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                self.assertTrue(
                    user.check_password(self.passwords[username])
                )

        owner = user_model.objects.get(username="demo_owner")
        self.assertFalse(owner.check_password(weak_password))
        self.assertFalse(owner.check_password(mismatch))

        combined_output = "\n".join(output) + stderr
        for secret_value in (
            owner_password,
            mismatch,
            weak_password,
            *(self.passwords[username] for username in EXPECTED_USERNAMES[1:]),
        ):
            self.assertNotIn(secret_value, combined_output)

    def test_prepared_users_do_not_retain_plaintext_passwords_before_save(self):
        user_model = get_user_model()
        observed = {}
        plaintexts = tuple(self.passwords.values())

        def observe_user_before_save(sender, instance, **kwargs):
            if instance.username not in self.passwords:
                return
            observed[instance.username] = {
                "private_password": instance._password,
                "encoded_password": instance.password,
                "matches_plaintext": instance.check_password(
                    self.passwords[instance.username]
                ),
                "string_values": tuple(
                    value
                    for value in instance.__dict__.values()
                    if isinstance(value, str)
                ),
            }

        pre_save.connect(observe_user_before_save, sender=user_model)
        try:
            output, stderr, _ = self.run_with_passwords(self.passwords)
        finally:
            pre_save.disconnect(observe_user_before_save, sender=user_model)

        self.assertEqual(output, EXPECTED_CREATED_OUTPUT)
        self.assertEqual(stderr, "")
        self.assertEqual(set(observed), set(EXPECTED_USERNAMES))
        for username, state in observed.items():
            with self.subTest(username=username):
                self.assertIsNone(state["private_password"])
                self.assertTrue(state["matches_plaintext"])
                self.assertNotEqual(
                    state["encoded_password"],
                    self.passwords[username],
                )
                for plaintext in plaintexts:
                    self.assertNotIn(plaintext, state["encoded_password"])
                    for value in state["string_values"]:
                        self.assertNotIn(plaintext, value)

    def test_command_output_contains_no_plaintext_or_encoded_passwords(self):
        output, stderr, _ = self.run_with_passwords(self.passwords)

        user_model = get_user_model()
        combined_output = "\n".join(output) + stderr
        for username in EXPECTED_USERNAMES:
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                self.assertNotIn(self.passwords[username], combined_output)
                self.assertNotIn(user.password, combined_output)


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class AccountConflictTests(DemoUsersSecurityTestBase):
    def test_incorrect_email_is_rejected_without_modifying_account(self):
        self.create_demo_user(
            "demo_owner",
            email="incorrect-owner@example.invalid",
        )
        result = self.assert_conflict_rejected("email")
        self.assertIn("demo_owner", result["message"])

    def test_incorrect_first_or_last_name_is_rejected_without_modification(self):
        self.create_demo_user(
            "demo_receptionist",
            first_name="Incorrect",
            last_name="Name",
        )
        result = self.assert_conflict_rejected("first name.*last name")
        self.assertIn("demo_receptionist", result["message"])

    def test_incorrect_group_membership_is_rejected_without_modification(self):
        self.create_demo_user(
            "demo_owner",
            group_name=Role.RECEPTIONIST.value,
        )
        result = self.assert_conflict_rejected("group membership")
        self.assertIn("demo_owner", result["message"])

    def test_additional_group_membership_is_rejected_without_modification(self):
        self.create_demo_user(
            "demo_owner",
            extra_group_names=(Role.OT.value,),
        )
        result = self.assert_conflict_rejected("group membership")
        self.assertIn("demo_owner", result["message"])

    def test_inactive_demo_account_is_rejected_without_reactivation(self):
        self.create_demo_user("demo_owner", is_active=False)
        result = self.assert_conflict_rejected("active status")
        self.assertFalse(
            get_user_model().objects.get(username="demo_owner").is_active
        )
        self.assertIn("demo_owner", result["message"])

    def test_staff_demo_account_is_rejected_without_privilege_change(self):
        self.create_demo_user("demo_owner", is_staff=True)
        result = self.assert_conflict_rejected("staff status")
        self.assertTrue(
            get_user_model().objects.get(username="demo_owner").is_staff
        )
        self.assertIn("demo_owner", result["message"])

    def test_superuser_demo_account_is_rejected_without_privilege_change(self):
        self.create_demo_user("demo_owner", is_superuser=True)
        result = self.assert_conflict_rejected("superuser status")
        self.assertTrue(
            get_user_model().objects.get(username="demo_owner").is_superuser
        )
        self.assertIn("demo_owner", result["message"])

    def test_demo_account_with_direct_permissions_is_rejected(self):
        permission = Permission.objects.get(
            content_type__app_label="clinic",
            codename="view_client",
        )
        self.create_demo_user(
            "demo_owner",
            direct_permissions=(permission,),
        )
        result = self.assert_conflict_rejected("direct permissions")
        self.assertTrue(
            get_user_model()
            .objects.get(username="demo_owner")
            .user_permissions.filter(pk=permission.pk)
            .exists()
        )
        self.assertIn("demo_owner", result["message"])

    def test_therapist_linked_to_unrelated_user_is_rejected(self):
        unrelated_user = get_user_model().objects.create_user(
            username="unrelated-user",
            password=self.generate_password(),
        )
        ot1 = Therapist.objects.get(code="OT1")
        ot1.user = unrelated_user
        ot1.save(update_fields=["user"])

        result = self.assert_conflict_rejected(
            "Therapist 'OT1' is already linked to a different user"
        )
        self.assertEqual(
            Therapist.objects.get(code="OT1").user_id,
            unrelated_user.pk,
        )
        self.assertIn("different user", result["message"])

    def test_demo_ot_linked_to_wrong_therapist_is_rejected(self):
        demo_ot1 = self.create_demo_user("demo_ot1")
        Therapist.objects.create(code="OT2", user=demo_ot1)

        result = self.assert_conflict_rejected(
            "unexpected therapist link"
        )
        self.assertIn("OT2", result["message"])

    def test_owner_with_unexpected_therapist_profile_is_rejected(self):
        owner = self.create_demo_user("demo_owner")
        ot1 = Therapist.objects.get(code="OT1")
        ot1.user = owner
        ot1.save(update_fields=["user"])

        result = self.assert_conflict_rejected(
            "unexpected therapist link"
        )
        self.assertIn("OT1", result["message"])

    def test_receptionist_with_unexpected_therapist_profile_is_rejected(self):
        receptionist = self.create_demo_user("demo_receptionist")
        ot1 = Therapist.objects.get(code="OT1")
        ot1.user = receptionist
        ot1.save(update_fields=["user"])

        result = self.assert_conflict_rejected(
            "unexpected therapist link"
        )
        self.assertIn("OT1", result["message"])


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class TransactionRollbackTests(DemoUsersSecurityTestBase):
    def test_ot2_linking_failure_rolls_back_everything_and_prints_no_success(self):
        user_model = get_user_model()
        unrelated_password = self.generate_password()
        unrelated_user = user_model.objects.create_user(
            username="unrelated-user",
            email="unrelated@example.invalid",
            password=unrelated_password,
            first_name="Unrelated",
            last_name="Person",
        )
        unrelated_user.groups.add(
            Group.objects.get(name=Role.OT.value)
        )
        superuser = user_model.objects.create_superuser(
            username="existing-superuser",
            email="superuser@example.invalid",
            password=self.generate_password(),
            first_name="Existing",
            last_name="Administrator",
        )

        users_before = self.all_user_state()
        groups_before = self.group_permission_state()
        therapists_before = self.therapist_state()
        clients_before = self.client_state()
        appointments_before = self.appointment_state()
        ot1_pk = Therapist.objects.get(code="OT1").pk

        observed = {
            "ot2_created_unlinked": False,
            "ot2_linking_attempted": False,
        }

        def fail_ot2_linking(sender, instance, **kwargs):
            if instance.code != "OT2":
                return
            if instance.user_id is None:
                observed["ot2_created_unlinked"] = True
                return
            observed["ot2_linking_attempted"] = True
            raise RuntimeError("controlled failure during OT2 linking")

        pre_save.connect(fail_ot2_linking, sender=Therapist, weak=False)
        stdout = StringIO()
        stderr = StringIO()
        try:
            with (
                patch("sys.stdin", InteractiveStdin()),
                patch(
                    "getpass.getpass",
                    side_effect=self.password_supplier(self.passwords),
                ) as mocked,
            ):
                with self.assertRaisesRegex(
                    CommandError,
                    "no changes were saved",
                ) as caught:
                    call_command(
                        "setup_demo_users",
                        stdout=stdout,
                        stderr=stderr,
                    )
        finally:
            pre_save.disconnect(fail_ot2_linking, sender=Therapist)

        self.assertTrue(observed["ot2_created_unlinked"])
        self.assertTrue(observed["ot2_linking_attempted"])
        self.assertEqual(mocked.call_count, 8)
        self.assertNotIn("controlled failure", str(caught.exception))
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(stderr.getvalue(), "")

        self.assertEqual(self.all_user_state(), users_before)
        self.assertEqual(user_model.objects.count(), 2)
        self.assertFalse(
            user_model.objects.filter(
                username__in=EXPECTED_USERNAMES
            ).exists()
        )
        self.assertEqual(self.therapist_state(), therapists_before)
        self.assertEqual(Therapist.objects.count(), 1)
        self.assertFalse(Therapist.objects.filter(code="OT2").exists())
        ot1 = Therapist.objects.get(code="OT1")
        self.assertEqual(ot1.pk, ot1_pk)
        self.assertIsNone(ot1.user_id)
        self.assertEqual(self.group_permission_state(), groups_before)
        self.assertEqual(self.client_state(), clients_before)
        self.assertEqual(self.appointment_state(), appointments_before)
        self.assertEqual(Client.objects.count(), 1)
        self.assertEqual(Appointment.objects.count(), 1)
        self.assertEqual(superuser.pk, user_model.objects.get(username="existing-superuser").pk)
        self.assertTrue(
            user_model.objects.get(pk=unrelated_user.pk).groups.filter(
                name=Role.OT.value
            ).exists()
        )
