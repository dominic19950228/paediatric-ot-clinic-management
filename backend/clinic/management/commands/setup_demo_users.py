"""Management command that creates synthetic development demo users."""

from dataclasses import dataclass

import getpass
import sys
import warnings

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, IntegrityError, transaction

from clinic.models import Therapist
from clinic.roles import Role, get_role_permissions


@dataclass(frozen=True)
class DemoAccount:
    username: str
    group: Role
    first_name: str
    last_name: str
    email: str
    therapist_code: str | None = None
    create_therapist_if_missing: bool = False


DEMO_ACCOUNTS = (
    DemoAccount(
        username="demo_owner",
        group=Role.OWNER,
        first_name="Demo",
        last_name="Owner",
        email="owner@example.invalid",
    ),
    DemoAccount(
        username="demo_receptionist",
        group=Role.RECEPTIONIST,
        first_name="Demo",
        last_name="Receptionist",
        email="receptionist@example.invalid",
    ),
    DemoAccount(
        username="demo_ot1",
        group=Role.OT,
        first_name="Demo",
        last_name="Therapist One",
        email="ot1@example.invalid",
        therapist_code="OT1",
    ),
    DemoAccount(
        username="demo_ot2",
        group=Role.OT,
        first_name="Demo",
        last_name="Therapist Two",
        email="ot2@example.invalid",
        therapist_code="OT2",
        create_therapist_if_missing=True,
    ),
)


@dataclass(frozen=True)
class _SetupPlan:
    new_accounts: tuple[DemoAccount, ...]
    unchanged_accounts: tuple[DemoAccount, ...]
    therapists_to_create: tuple[str, ...]
    therapist_links: tuple[tuple[str, str], ...]


class Command(BaseCommand):
    help = "Create synthetic demo user accounts for local development."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report planned changes without writing to the database.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "setup_demo_users is disabled when Django DEBUG is False."
            )

        dry_run = options["dry_run"]
        self._load_and_validate_groups()
        plan = self._build_plan()

        if dry_run:
            for message in self._dry_run_messages(plan):
                self.stdout.write(message)
            return

        prepared_users = self._prepare_new_users(plan.new_accounts)
        committed_plan = self._apply_setup(prepared_users)

        for message in self._success_messages(committed_plan):
            self.stdout.write(message)

    def _load_and_validate_groups(self, lock=False):
        role_names = [role.value for role in Role]
        queryset = Group.objects.filter(name__in=role_names)
        if lock:
            queryset = queryset.select_for_update()
        groups = list(
            queryset.prefetch_related("permissions__content_type")
        )
        groups_by_name = {group.name: group for group in groups}

        missing_groups = sorted(set(role_names) - set(groups_by_name))
        if missing_groups:
            raise CommandError(
                "Missing required business group(s): "
                + ", ".join(missing_groups)
                + ". Run `python manage.py setup_roles` first."
            )

        for role in Role:
            group = groups_by_name[role.value]
            actual_permissions = {
                f"{permission.content_type.app_label}.{permission.codename}"
                for permission in group.permissions.all()
            }
            expected_permissions = set(get_role_permissions(role))
            if actual_permissions != expected_permissions:
                raise CommandError(
                    f"Business group {role.value!r} permissions do not match "
                    "the configured role definitions. Run "
                    "`python manage.py setup_roles` first."
                )

        return groups_by_name

    def _load_account_state(self, lock=False):
        user_model = get_user_model()
        usernames = [account.username for account in DEMO_ACCOUNTS]
        therapist_codes = [
            account.therapist_code
            for account in DEMO_ACCOUNTS
            if account.therapist_code
        ]

        user_queryset = user_model.objects.filter(
            username__in=usernames
        ).prefetch_related("groups", "user_permissions")
        therapist_queryset = Therapist.objects.filter(
            code__in=therapist_codes
        )
        if lock:
            user_queryset = user_queryset.select_for_update()
            therapist_queryset = therapist_queryset.select_for_update()

        users = list(user_queryset)
        therapists = list(therapist_queryset)
        users_by_username = {user.username: user for user in users}
        therapists_by_code = {
            therapist.code: therapist for therapist in therapists
        }

        user_ids = [user.pk for user in users]
        linked_by_user_id = {}
        if user_ids:
            linked_queryset = Therapist.objects.filter(user_id__in=user_ids)
            if lock:
                linked_queryset = linked_queryset.select_for_update()
            linked_by_user_id = {
                therapist.user_id: therapist
                for therapist in linked_queryset
            }

        return users_by_username, therapists_by_code, linked_by_user_id

    def _build_plan(self, lock=False):
        (
            users_by_username,
            therapists_by_code,
            linked_by_user_id,
        ) = self._load_account_state(lock)

        for account in DEMO_ACCOUNTS:
            code = account.therapist_code
            if (
                code
                and not account.create_therapist_if_missing
                and code not in therapists_by_code
            ):
                raise CommandError(
                    f"Required therapist {code!r} does not exist. Run "
                    "`python manage.py seed_demo` first."
                )

        new_accounts = []
        unchanged_accounts = []
        for account in DEMO_ACCOUNTS:
            user = users_by_username.get(account.username)
            if user is None:
                new_accounts.append(account)
                continue
            self._validate_existing_account(
                account,
                user,
                linked_by_user_id,
            )
            unchanged_accounts.append(account)

        therapists_to_create = []
        therapist_links = []
        for account in DEMO_ACCOUNTS:
            code = account.therapist_code
            if code is None:
                continue

            user = users_by_username.get(account.username)
            therapist = therapists_by_code.get(code)

            if therapist is None:
                if user is not None:
                    raise CommandError(
                        f"Existing user {account.username!r} is not linked "
                        f"to therapist {code!r}. No changes were made."
                    )
                if not account.create_therapist_if_missing:
                    raise CommandError(
                        f"Required therapist {code!r} does not exist. Run "
                        "`python manage.py seed_demo` first."
                    )
                therapists_to_create.append(code)
                therapist_links.append((account.username, code))
                continue

            if therapist.user_id is not None:
                if user is None or therapist.user_id != user.pk:
                    raise CommandError(
                        f"Therapist {code!r} is already linked to a "
                        "different user. No changes were made."
                    )
                continue

            if user is not None:
                raise CommandError(
                    f"Existing user {account.username!r} is not linked to "
                    f"therapist {code!r}. No changes were made."
                )
            therapist_links.append((account.username, code))

        return _SetupPlan(
            new_accounts=tuple(new_accounts),
            unchanged_accounts=tuple(unchanged_accounts),
            therapists_to_create=tuple(therapists_to_create),
            therapist_links=tuple(therapist_links),
        )

    def _validate_existing_account(
        self,
        account,
        user,
        linked_by_user_id,
    ):
        problems = []

        if user.email != account.email:
            problems.append("email")
        if user.first_name != account.first_name:
            problems.append("first name")
        if user.last_name != account.last_name:
            problems.append("last name")

        group_names = {group.name for group in user.groups.all()}
        if group_names != {account.group.value}:
            problems.append(
                f"group membership (expected {account.group.value})"
            )

        if not user.is_active:
            problems.append("active status")
        if user.is_staff:
            problems.append("staff status")
        if user.is_superuser:
            problems.append("superuser status")
        if list(user.user_permissions.all()):
            problems.append("direct permissions")

        profile = linked_by_user_id.get(user.pk)
        if account.therapist_code is None:
            if profile is not None:
                problems.append(
                    f"unexpected therapist link ({profile.code})"
                )
        elif profile is None:
            problems.append(
                f"missing therapist link ({account.therapist_code})"
            )
        elif profile.code != account.therapist_code:
            problems.append(
                f"unexpected therapist link ({profile.code})"
            )

        if problems:
            raise CommandError(
                f"Existing user {account.username!r} conflicts with the demo "
                "account configuration: "
                + "; ".join(problems)
                + ". No changes were made."
            )

    def _prepare_new_users(self, new_accounts):
        if not new_accounts:
            return {}

        self._require_interactive_terminal()
        user_model = get_user_model()
        prepared_users = {}

        for account in new_accounts:
            user = user_model(
                username=account.username,
                email=account.email,
                first_name=account.first_name,
                last_name=account.last_name,
                is_active=True,
                is_staff=False,
                is_superuser=False,
            )
            self._set_password_interactively(user)
            prepared_users[account.username] = user

        return prepared_users

    def _require_interactive_terminal(self):
        stdin = sys.stdin
        try:
            interactive = (
                stdin is not None
                and not getattr(stdin, "closed", False)
                and bool(stdin.isatty())
            )
        except (AttributeError, OSError, ValueError):
            interactive = False
        if not interactive:
            raise CommandError(
                "Password input requires an interactive terminal. "
                "No changes were made."
            )

    def _read_password(self, prompt):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise CommandError(
                "Secure password input is unavailable. No changes were made."
            ) from None
        except (EOFError, KeyboardInterrupt):
            raise CommandError(
                "Password input was cancelled or unavailable. "
                "No changes were made."
            ) from None
        except OSError:
            raise CommandError(
                "Password input is unavailable. No changes were made."
            ) from None

    def _set_password_interactively(self, user):
        """Validate a password explicitly and store only its encoding.

        Direct assignment of the encoded password does not invoke Django's
        post-save password_changed() validator hooks.
        """
        username = user.get_username()

        while True:
            password = self._read_password(f"Password for {username}: ")
            if not password:
                del password
                self.stderr.write(
                    "Password cannot be empty. Please try again."
                )
                continue

            confirmation = self._read_password(
                f"Confirm password for {username}: "
            )
            if password != confirmation:
                del password, confirmation
                self.stderr.write(
                    "Passwords do not match. Please try again."
                )
                continue

            try:
                validate_password(password, user=user)
            except ValidationError:
                del password, confirmation
                self.stderr.write(
                    f"Password for {username} does not meet the configured "
                    "password requirements. Please try again."
                )
                continue

            user.password = make_password(password)
            del password, confirmation
            return

    def _apply_setup(self, prepared_users):
        try:
            with transaction.atomic():
                groups_by_name = self._load_and_validate_groups(lock=True)
                plan = self._build_plan(lock=True)
                new_usernames = {
                    account.username for account in plan.new_accounts
                }
                if not new_usernames.issubset(prepared_users):
                    raise CommandError(
                        "Demo account state changed while collecting "
                        "passwords. No changes were made."
                    )

                self._write_plan(
                    plan,
                    groups_by_name,
                    prepared_users,
                )
                return plan
        except CommandError:
            raise
        except IntegrityError:
            raise CommandError(
                "Demo account setup could not be completed because of a "
                "database constraint conflict; no changes were saved."
            ) from None
        except DatabaseError:
            raise CommandError(
                "Demo account setup could not be completed because of a "
                "database error; no changes were saved."
            ) from None
        except Exception:
            raise CommandError(
                "Demo account setup failed; no changes were saved."
            ) from None

    def _write_plan(self, plan, groups_by_name, prepared_users):
        link_codes = {code for _, code in plan.therapist_links}

        for code in plan.therapists_to_create:
            Therapist.objects.create(code=code)

        therapists_by_code = {}
        if link_codes:
            therapists_by_code = {
                therapist.code: therapist
                for therapist in Therapist.objects.select_for_update().filter(
                    code__in=link_codes
                )
            }
        if set(therapists_by_code) != link_codes:
            raise CommandError(
                "A required therapist changed during setup. "
                "No changes were saved."
            )

        created_users = {}
        for account in plan.new_accounts:
            user = prepared_users[account.username]
            user.save()
            user.groups.set([groups_by_name[account.group.value]])
            created_users[account.username] = user

        for username, code in plan.therapist_links:
            user = created_users.get(username)
            if user is None:
                raise CommandError(
                    "An existing demo account requires manual therapist "
                    "linking. No changes were saved."
                )
            therapist = therapists_by_code.get(code)
            if therapist is None or therapist.user_id is not None:
                raise CommandError(
                    f"Therapist {code!r} is not available for linking. "
                    "No changes were saved."
                )
            therapist.user = user
            therapist.save(update_fields=["user", "updated_at"])

    def _dry_run_messages(self, plan):
        new_usernames = {
            account.username for account in plan.new_accounts
        }
        therapists_to_create = set(plan.therapists_to_create)
        messages = []

        for account in DEMO_ACCOUNTS:
            username = account.username
            if username not in new_usernames:
                messages.append(f"{username}: unchanged")
            elif account.therapist_code is None:
                messages.append(
                    f"{username}: would create, "
                    f"group={account.group.value}"
                )
            elif account.therapist_code in therapists_to_create:
                messages.append(
                    f"{username}: would create, "
                    f"group={account.group.value}, "
                    f"create and link={account.therapist_code}"
                )
            else:
                messages.append(
                    f"{username}: would create, "
                    f"group={account.group.value}, "
                    f"link={account.therapist_code}"
                )

        messages.extend(
            [
                "",
                "Summary:",
                f"Users to create: {len(plan.new_accounts)}",
                f"Users unchanged: {len(plan.unchanged_accounts)}",
                "Therapists to create: "
                f"{len(plan.therapists_to_create)}",
                "Therapist links to create: "
                f"{len(plan.therapist_links)}",
            ]
        )
        return messages

    def _success_messages(self, plan):
        new_usernames = {
            account.username for account in plan.new_accounts
        }
        messages = []

        for account in DEMO_ACCOUNTS:
            username = account.username
            if username not in new_usernames:
                messages.append(f"{username}: unchanged")
            elif account.therapist_code is None:
                messages.append(f"{username}: created")
            else:
                messages.append(
                    f"{username}: created, "
                    f"linked to {account.therapist_code}"
                )

        messages.extend(
            [
                "",
                f"Users created: {len(plan.new_accounts)}",
                f"Users unchanged: {len(plan.unchanged_accounts)}",
                f"Therapists created: {len(plan.therapists_to_create)}",
                f"Therapists linked: {len(plan.therapist_links)}",
            ]
        )
        return messages
