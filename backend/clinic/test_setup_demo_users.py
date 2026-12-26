"""Automated tests for the setup_demo_users management command."""

import secrets
from datetime import date, datetime, timedelta, timezone as dt_timezone
from io import StringIO

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from unittest.mock import patch

from .models import Appointment, Client, Room, Site, Therapist
from .roles import Role, get_role_permissions

FAST_PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

EXPECTED_ACCOUNT_DETAILS = {
    "demo_owner": {
        "group": Role.OWNER,
        "first_name": "Demo",
        "last_name": "Owner",
        "email": "owner@example.invalid",
    },
    "demo_receptionist": {
        "group": Role.RECEPTIONIST,
        "first_name": "Demo",
        "last_name": "Receptionist",
        "email": "receptionist@example.invalid",
    },
    "demo_ot1": {
        "group": Role.OT,
        "first_name": "Demo",
        "last_name": "Therapist One",
        "email": "ot1@example.invalid",
    },
    "demo_ot2": {
        "group": Role.OT,
        "first_name": "Demo",
        "last_name": "Therapist Two",
        "email": "ot2@example.invalid",
    },
}
EXPECTED_USERNAMES = tuple(EXPECTED_ACCOUNT_DETAILS)

EXPECTED_CREATED_OUTPUT = [
    "demo_owner: created",
    "demo_receptionist: created",
    "demo_ot1: created, linked to OT1",
    "demo_ot2: created, linked to OT2",
    "",
    "Users created: 4",
    "Users unchanged: 0",
    "Therapists created: 1",
    "Therapists linked: 2",
]
EXPECTED_UNCHANGED_OUTPUT = [
    "demo_owner: unchanged",
    "demo_receptionist: unchanged",
    "demo_ot1: unchanged",
    "demo_ot2: unchanged",
    "",
    "Users created: 0",
    "Users unchanged: 4",
    "Therapists created: 0",
    "Therapists linked: 0",
]
EXPECTED_FRESH_DRY_RUN_OUTPUT = [
    "demo_owner: would create, group=Owner",
    "demo_receptionist: would create, group=Receptionist",
    "demo_ot1: would create, group=OT, link=OT1",
    "demo_ot2: would create, group=OT, create and link=OT2",
    "",
    "Summary:",
    "Users to create: 4",
    "Users unchanged: 0",
    "Therapists to create: 1",
    "Therapist links to create: 2",
]
EXPECTED_MIXED_DRY_RUN_OUTPUT = [
    "demo_owner: unchanged",
    "demo_receptionist: would create, group=Receptionist",
    "demo_ot1: would create, group=OT, link=OT1",
    "demo_ot2: would create, group=OT, create and link=OT2",
    "",
    "Summary:",
    "Users to create: 3",
    "Users unchanged: 1",
    "Therapists to create: 1",
    "Therapist links to create: 2",
]
EXPECTED_UNCHANGED_DRY_RUN_OUTPUT = [
    "demo_owner: unchanged",
    "demo_receptionist: unchanged",
    "demo_ot1: unchanged",
    "demo_ot2: unchanged",
    "",
    "Summary:",
    "Users to create: 0",
    "Users unchanged: 4",
    "Therapists to create: 0",
    "Therapist links to create: 0",
]


class InteractiveStdin:
    """Minimal interactive standard input used only for command tests."""

    closed = False

    def isatty(self):
        return True


class DemoUsersCommandTestBase(TestCase):
    maxDiff = None

    @staticmethod
    def generate_password():
        return secrets.token_urlsafe(32)

    @classmethod
    def setUpTestData(cls):
        call_command("setup_roles", stdout=StringIO(), stderr=StringIO())
        cls.passwords = {
            username: cls.generate_password()
            for username in EXPECTED_USERNAMES
        }

        cls.site = Site.objects.create(code="S1")
        cls.room = Room.objects.create(code="R1", site=cls.site)
        cls.ot1 = Therapist.objects.create(code="OT1")
        cls.clinic_client = Client.objects.create(
            code="C1",
            name="Synthetic Client",
            dob=date(2018, 1, 2),
            assigned_therapist=cls.ot1,
        )
        start = datetime(2027, 1, 4, 9, 0, tzinfo=dt_timezone.utc)
        cls.appointment = Appointment.objects.create(
            code="A1",
            client=cls.clinic_client,
            therapist=cls.ot1,
            room=cls.room,
            start=start,
            end=start + timedelta(hours=1),
        )

    @staticmethod
    def password_supplier(passwords):
        def supply_password(prompt=""):
            for username, password in passwords.items():
                if username in prompt:
                    return password
            raise AssertionError("Unexpected password prompt")

        return supply_password

    @classmethod
    def run_with_passwords(cls, passwords, *options):
        stdout = StringIO()
        stderr = StringIO()
        with (
            patch("sys.stdin", InteractiveStdin()),
            patch(
                "getpass.getpass",
                side_effect=cls.password_supplier(passwords),
            ) as mocked,
        ):
            call_command(
                "setup_demo_users",
                *options,
                stdout=stdout,
                stderr=stderr,
            )
        return stdout.getvalue().splitlines(), stderr.getvalue(), mocked

    @classmethod
    def run_without_prompts(cls, *options, stdin=None):
        stdout = StringIO()
        stderr = StringIO()
        with (
            patch("sys.stdin", stdin),
            patch(
                "getpass.getpass",
                side_effect=AssertionError("Passwords must not be requested"),
            ) as mocked,
        ):
            call_command(
                "setup_demo_users",
                *options,
                stdout=stdout,
                stderr=stderr,
            )
        return stdout.getvalue().splitlines(), stderr.getvalue(), mocked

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
    def user_state(user):
        return {
            "pk": user.pk,
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "password": user.password,
            "is_active": user.is_active,
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
            "group_ids": tuple(
                user.groups.order_by("pk").values_list("pk", flat=True)
            ),
            "direct_permission_ids": tuple(
                user.user_permissions.order_by("pk").values_list(
                    "pk", flat=True
                )
            ),
        }

    def demo_account_state(self):
        users = get_user_model().objects.filter(
            username__in=EXPECTED_USERNAMES
        )
        return {user.username: self.user_state(user) for user in users}

    @staticmethod
    def therapist_state():
        return {
            therapist.code: (therapist.pk, therapist.user_id)
            for therapist in Therapist.objects.order_by("code")
        }


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class DemoAccountCreationTests(DemoUsersCommandTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.created_output, cls.created_stderr, cls.password_input = (
            cls.run_with_passwords(cls.passwords)
        )

    def test_fresh_run_reports_expected_created_summary(self):
        self.assertEqual(self.created_output, EXPECTED_CREATED_OUTPUT)
        self.assertEqual(self.created_stderr, "")
        self.assertEqual(self.password_input.call_count, 8)

    def test_creates_exact_accounts_with_expected_metadata_flags_and_groups(self):
        user_model = get_user_model()
        self.assertEqual(
            set(
                user_model.objects.values_list("username", flat=True)
            ),
            set(EXPECTED_USERNAMES),
        )
        self.assertEqual(user_model.objects.count(), 4)

        for username, expected in EXPECTED_ACCOUNT_DETAILS.items():
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                self.assertEqual(user.username, username)
                self.assertEqual(user.first_name, expected["first_name"])
                self.assertEqual(user.last_name, expected["last_name"])
                self.assertEqual(user.email, expected["email"])
                self.assertTrue(user.is_active)
                self.assertFalse(user.is_staff)
                self.assertFalse(user.is_superuser)

                group_names = list(
                    user.groups.values_list("name", flat=True)
                )
                self.assertEqual(
                    group_names,
                    [expected["group"].value],
                )
                self.assertEqual(user.groups.count(), 1)
                self.assertEqual(user.user_permissions.count(), 0)

    def test_accounts_have_role_permissions_through_group_membership_only(self):
        user_model = get_user_model()
        for username, expected in EXPECTED_ACCOUNT_DETAILS.items():
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                expected_permissions = set(
                    get_role_permissions(expected["group"])
                )
                self.assertEqual(
                    user.get_group_permissions(),
                    expected_permissions,
                )
                self.assertEqual(
                    user.get_all_permissions(),
                    expected_permissions,
                )
                self.assertFalse(user.user_permissions.exists())

    def test_accounts_authenticate_with_own_passwords_and_reject_incorrect(self):
        user_model = get_user_model()
        for username in EXPECTED_USERNAMES:
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                authenticated = authenticate(
                    username=username,
                    password=self.passwords[username],
                )
                self.assertIsNotNone(authenticated)
                self.assertEqual(authenticated.pk, user.pk)
                self.assertIsNone(
                    authenticate(
                        username=username,
                        password=self.passwords[username] + "-incorrect",
                    )
                )

    def test_stored_passwords_are_hashed_not_plaintext(self):
        user_model = get_user_model()
        for username in EXPECTED_USERNAMES:
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                plaintext = self.passwords[username]
                self.assertNotEqual(user.password, plaintext)
                self.assertNotIn(plaintext, user.password)
                self.assertTrue(user.check_password(plaintext))
                self.assertFalse(
                    user.check_password(plaintext + "-incorrect")
                )


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class DemoTherapistRelationshipTests(DemoUsersCommandTestBase):
    def test_fresh_run_reuses_ot1_creates_ot2_and_links_ot_accounts(self):
        original_ot1_pk = self.ot1.pk
        output, stderr, _ = self.run_with_passwords(self.passwords)

        self.assertEqual(output, EXPECTED_CREATED_OUTPUT)
        self.assertEqual(stderr, "")
        self.assertEqual(Therapist.objects.count(), 2)

        user_model = get_user_model()
        ot1 = Therapist.objects.get(code="OT1")
        ot2 = Therapist.objects.get(code="OT2")
        demo_ot1 = user_model.objects.get(username="demo_ot1")
        demo_ot2 = user_model.objects.get(username="demo_ot2")

        self.assertEqual(ot1.pk, original_ot1_pk)
        self.assertEqual(ot1.user_id, demo_ot1.pk)
        self.assertEqual(ot2.user_id, demo_ot2.pk)

    def test_owner_and_receptionist_have_no_therapist_profiles(self):
        self.run_with_passwords(self.passwords)
        user_model = get_user_model()

        for username in ("demo_owner", "demo_receptionist"):
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                self.assertFalse(
                    Therapist.objects.filter(user_id=user.pk).exists()
                )

    def test_reuses_existing_available_ot2_and_links_it_to_demo_ot2(self):
        ot2 = Therapist.objects.create(code="OT2")
        original_ot2_pk = ot2.pk

        self.run_with_passwords(self.passwords)

        ot2 = Therapist.objects.get(code="OT2")
        demo_ot2 = get_user_model().objects.get(username="demo_ot2")
        self.assertEqual(ot2.pk, original_ot2_pk)
        self.assertEqual(ot2.user_id, demo_ot2.pk)
        self.assertEqual(Therapist.objects.count(), 2)

    def test_preserves_client_assignments_and_appointments_without_extras(self):
        original_ot1_pk = self.ot1.pk
        original_client_pk = self.clinic_client.pk
        original_appointment_pk = self.appointment.pk

        self.run_with_passwords(self.passwords)

        ot1 = Therapist.objects.get(code="OT1")
        clinic_client = Client.objects.get(pk=original_client_pk)
        appointment = Appointment.objects.get(pk=original_appointment_pk)

        self.assertEqual(ot1.pk, original_ot1_pk)
        self.assertEqual(clinic_client.pk, original_client_pk)
        self.assertEqual(clinic_client.assigned_therapist_id, original_ot1_pk)
        self.assertEqual(appointment.pk, original_appointment_pk)
        self.assertEqual(appointment.client_id, original_client_pk)
        self.assertEqual(appointment.therapist_id, original_ot1_pk)
        self.assertEqual(Client.objects.count(), 1)
        self.assertEqual(Appointment.objects.count(), 1)


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class DemoAccountIdempotencyTests(DemoUsersCommandTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.first_output, cls.first_stderr, cls.first_password_input = (
            cls.run_with_passwords(cls.passwords)
        )

    def test_second_run_is_idempotent_and_preserves_all_existing_state(self):
        self.assertEqual(self.first_output, EXPECTED_CREATED_OUTPUT)
        self.assertEqual(self.first_stderr, "")

        users_before = self.demo_account_state()
        therapists_before = self.therapist_state()
        client_ids_before = tuple(
            Client.objects.order_by("pk").values_list("pk", flat=True)
        )
        appointment_ids_before = tuple(
            Appointment.objects.order_by("pk").values_list("pk", flat=True)
        )
        self.assertEqual(len(users_before), 4)
        self.assertEqual(set(therapists_before), {"OT1", "OT2"})

        output, stderr, mocked = self.run_without_prompts(stdin=None)

        self.assertEqual(output, EXPECTED_UNCHANGED_OUTPUT)
        self.assertEqual(stderr, "")
        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(get_user_model().objects.count(), 4)
        self.assertEqual(Therapist.objects.count(), 2)
        self.assertEqual(self.demo_account_state(), users_before)
        self.assertEqual(self.therapist_state(), therapists_before)
        self.assertEqual(
            tuple(
                Client.objects.order_by("pk").values_list("pk", flat=True)
            ),
            client_ids_before,
        )
        self.assertEqual(
            tuple(
                Appointment.objects.order_by("pk").values_list(
                    "pk", flat=True
                )
            ),
            appointment_ids_before,
        )

    def test_unrelated_users_and_superusers_are_unchanged(self):
        user_model = get_user_model()
        shared_password = self.generate_password()
        unrelated = user_model.objects.create_user(
            username="unrelated-user",
            email="unrelated@example.invalid",
            password=shared_password,
            first_name="Unrelated",
            last_name="Person",
        )
        superuser = user_model.objects.create_superuser(
            username="existing-superuser",
            email="superuser@example.invalid",
            password=shared_password,
            first_name="Existing",
            last_name="Administrator",
        )
        tracked_ids = (unrelated.pk, superuser.pk)
        before = {
            user.pk: self.user_state(user)
            for user in (unrelated, superuser)
        }

        output, stderr, mocked = self.run_without_prompts(stdin=None)

        self.assertEqual(output, EXPECTED_UNCHANGED_OUTPUT)
        self.assertEqual(stderr, "")
        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(user_model.objects.count(), 6)
        self.assertEqual(
            {
                user.pk: self.user_state(user)
                for user in user_model.objects.filter(pk__in=tracked_ids)
            },
            before,
        )
        self.assertFalse(
            Therapist.objects.filter(user_id__in=tracked_ids).exists()
        )
        self.assertTrue(
            user_model.objects.get(pk=superuser.pk).is_superuser
        )

    def test_dry_run_after_creation_reports_unchanged_without_writes_or_prompts(self):
        users_before = self.demo_account_state()
        therapists_before = self.therapist_state()

        with CaptureQueriesContext(connection) as queries:
            output, stderr, mocked = self.run_without_prompts(
                "--dry-run",
                stdin=None,
            )

        self.assertEqual(output, EXPECTED_UNCHANGED_DRY_RUN_OUTPUT)
        self.assertEqual(stderr, "")
        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(self.write_queries(queries), [])
        self.assertEqual(self.demo_account_state(), users_before)
        self.assertEqual(self.therapist_state(), therapists_before)


@override_settings(DEBUG=True, PASSWORD_HASHERS=FAST_PASSWORD_HASHERS)
class DemoAccountDryRunTests(DemoUsersCommandTestBase):
    def capture_dry_run_without_terminal(self):
        stdout = StringIO()
        stderr = StringIO()
        with (
            patch("sys.stdin", None),
            patch(
                "getpass.getpass",
                side_effect=AssertionError("Passwords must not be requested"),
            ) as mocked,
            CaptureQueriesContext(connection) as queries,
        ):
            call_command(
                "setup_demo_users",
                "--dry-run",
                stdout=stdout,
                stderr=stderr,
            )
        return (
            stdout.getvalue().splitlines(),
            stderr.getvalue(),
            mocked,
            queries,
        )

    def test_fresh_dry_run_is_read_only_promptless_and_reports_expected_plan(self):
        output, stderr, mocked, queries = self.capture_dry_run_without_terminal()

        self.assertEqual(output, EXPECTED_FRESH_DRY_RUN_OUTPUT)
        self.assertEqual(stderr, "")
        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(self.write_queries(queries), [])
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(Therapist.objects.count(), 1)
        self.assertEqual(Therapist.objects.get(code="OT1").user_id, None)
        self.assertFalse(Therapist.objects.filter(code="OT2").exists())
        self.assertEqual(Client.objects.count(), 1)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_dry_run_reports_mixed_missing_and_unchanged_accounts_without_writes(self):
        user_model = get_user_model()
        owner_details = EXPECTED_ACCOUNT_DETAILS["demo_owner"]
        owner = user_model.objects.create_user(
            username="demo_owner",
            email=owner_details["email"],
            password=self.passwords["demo_owner"],
            first_name=owner_details["first_name"],
            last_name=owner_details["last_name"],
        )
        owner.groups.set(
            [Group.objects.get(name=Role.OWNER.value)]
        )
        owner_before = self.user_state(owner)

        output, stderr, mocked, queries = self.capture_dry_run_without_terminal()

        self.assertEqual(output, EXPECTED_MIXED_DRY_RUN_OUTPUT)
        self.assertEqual(stderr, "")
        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(self.write_queries(queries), [])
        self.assertEqual(user_model.objects.count(), 1)
        self.assertEqual(
            self.user_state(user_model.objects.get(pk=owner.pk)),
            owner_before,
        )
        self.assertEqual(Therapist.objects.count(), 1)
        self.assertEqual(Therapist.objects.get(code="OT1").user_id, None)
        self.assertFalse(Therapist.objects.filter(code="OT2").exists())
