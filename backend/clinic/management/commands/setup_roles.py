"""Management command that synchronises clinic role groups with permissions."""

from collections import defaultdict
from dataclasses import dataclass

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from clinic.roles import Role, get_role_permissions


@dataclass(frozen=True)
class _RolePlan:
    name: str
    group: Group | None
    expected_ids: tuple[int, ...]
    missing_ids: tuple[int, ...]
    extra_ids: tuple[int, ...]


class Command(BaseCommand):
    help = "Synchronise clinic role groups with their model-level permissions."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report changes without writing to the database.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        role_permissions = {
            role.value: get_role_permissions(role) for role in Role
        }
        required_permissions = sorted(
            {
                permission
                for permissions in role_permissions.values()
                for permission in permissions
            }
        )

        with transaction.atomic():
            permission_ids = self._resolve_permissions(required_permissions)
            plans = self._build_plans(role_permissions, permission_ids)
            if dry_run:
                messages = self._dry_run_messages(
                    plans, role_permissions, permission_ids
                )
            else:
                messages = self._apply_plans(plans)

        for message in messages:
            self.stdout.write(message)

    def _resolve_permissions(self, permission_strings):
        """Resolve every required permission before any group is modified."""
        specifications = {}
        syntax_errors = []

        for permission_string in permission_strings:
            app_label, has_dot, codename = permission_string.partition(".")
            action, has_underscore, model = codename.partition("_")

            if (
                not has_dot
                or not app_label
                or not codename
                or not has_underscore
                or not action
                or not model
            ):
                syntax_errors.append(permission_string)
                continue

            specifications[permission_string] = (app_label, model, codename)

        if syntax_errors:
            raise CommandError(
                "Invalid permission definition(s): "
                + ", ".join(sorted(syntax_errors))
                + "."
            )

        app_labels = {spec[0] for spec in specifications.values()}
        codenames = {spec[2] for spec in specifications.values()}
        permissions = Permission.objects.select_related("content_type").filter(
            content_type__app_label__in=app_labels,
            codename__in=codenames,
        )

        matches = defaultdict(list)
        for permission in permissions:
            key = f"{permission.content_type.app_label}.{permission.codename}"
            matches[key].append(permission)

        resolved = {}
        missing = []
        ambiguous = []
        mismatched = []

        for key, (app_label, model, codename) in specifications.items():
            candidates = matches.get(key, [])
            if not candidates:
                missing.append(key)
                continue
            if len(candidates) > 1:
                ambiguous.append(key)
                continue

            permission = candidates[0]
            if (
                permission.content_type.app_label != app_label
                or permission.content_type.model != model
                or permission.codename != codename
            ):
                mismatched.append(key)
                continue

            resolved[key] = permission.pk

        errors = []
        if missing:
            errors.append(
                "Missing required permission(s): " + ", ".join(sorted(missing)) + "."
            )
        if ambiguous:
            errors.append(
                "Ambiguous permission record(s): " + ", ".join(sorted(ambiguous)) + "."
            )
        if mismatched:
            errors.append(
                "Permission record(s) do not match the expected content type: "
                + ", ".join(sorted(mismatched))
                + "."
            )
        if errors:
            raise CommandError(" ".join(errors))

        return resolved

    def _build_plans(self, role_permissions, permission_ids):
        role_names = list(role_permissions)
        groups = Group.objects.filter(name__in=role_names).prefetch_related(
            "permissions"
        )
        groups_by_name = {group.name: group for group in groups}

        plans = []
        for role_name, permissions in role_permissions.items():
            expected_ids = {
                permission_ids[permission] for permission in permissions
            }
            group = groups_by_name.get(role_name)

            if group is None:
                plans.append(
                    _RolePlan(
                        name=role_name,
                        group=None,
                        expected_ids=tuple(sorted(expected_ids)),
                        missing_ids=(),
                        extra_ids=(),
                    )
                )
                continue

            current_ids = {
                permission.pk for permission in group.permissions.all()
            }
            plans.append(
                _RolePlan(
                    name=role_name,
                    group=group,
                    expected_ids=tuple(sorted(expected_ids)),
                    missing_ids=tuple(sorted(expected_ids - current_ids)),
                    extra_ids=tuple(sorted(current_ids - expected_ids)),
                )
            )

        return plans

    def _dry_run_messages(self, plans, role_permissions, permission_ids):
        permission_names_by_id = {
            permission_ids[permission]: permission
            for permissions in role_permissions.values()
            for permission in permissions
        }
        extra_ids = {pk for plan in plans for pk in plan.extra_ids}
        extra_names_by_id = {}
        if extra_ids:
            extra_permissions = Permission.objects.filter(
                pk__in=extra_ids
            ).select_related("content_type")
            extra_names_by_id = {
                permission.pk: (
                    f"{permission.content_type.app_label}.{permission.codename}"
                )
                for permission in extra_permissions
            }

        messages = []
        for plan in plans:
            if plan.group is None:
                messages.append(
                    f"{plan.name}: would be created, "
                    f"{len(plan.expected_ids)} permissions"
                )
                for permission_name in sorted(
                    permission_names_by_id[pk] for pk in plan.expected_ids
                ):
                    messages.append(f"  + {permission_name}")
            elif plan.missing_ids or plan.extra_ids:
                messages.append(
                    f"{plan.name}: would be updated, "
                    f"added={len(plan.missing_ids)}, "
                    f"removed={len(plan.extra_ids)}"
                )
                for permission_name in sorted(
                    permission_names_by_id[pk] for pk in plan.missing_ids
                ):
                    messages.append(f"  + {permission_name}")
                for permission_name in sorted(
                    extra_names_by_id[pk] for pk in plan.extra_ids
                ):
                    messages.append(f"  - {permission_name}")
            else:
                messages.append(f"{plan.name}: unchanged")
        return messages

    def _apply_plans(self, plans):
        messages = []
        for plan in plans:
            if plan.group is None:
                group = Group.objects.create(name=plan.name)
                if plan.expected_ids:
                    group.permissions.add(*plan.expected_ids)
                messages.append(
                    f"{plan.name}: created, {len(plan.expected_ids)} permissions"
                )
            elif plan.missing_ids or plan.extra_ids:
                if plan.missing_ids:
                    plan.group.permissions.add(*plan.missing_ids)
                if plan.extra_ids:
                    plan.group.permissions.remove(*plan.extra_ids)
                messages.append(
                    f"{plan.name}: updated, "
                    f"added={len(plan.missing_ids)}, "
                    f"removed={len(plan.extra_ids)}"
                )
            else:
                messages.append(f"{plan.name}: unchanged")
        return messages
