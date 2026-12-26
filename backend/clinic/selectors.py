"""Permission-aware QuerySet selectors for clinic records."""

from django.contrib.auth.models import Group
from django.db.models import QuerySet

from .access import resolve_business_role, resolve_therapist
from .models import Client
from .roles import Role, get_role_permissions

_VIEW_CLIENT_PERMISSION = "clinic.view_client"


def _has_role_permission(user, role: Role, permission: str) -> bool:
    """Check that the recognised business Group holds a model permission.

    Only the Group matching ``role.value`` and the user's membership in it
    are considered; direct user permissions, unrelated groups, ``is_staff``
    and ``is_superuser`` do not contribute.
    """
    app_label, codename = permission.split(".", 1)
    _, _, model = codename.partition("_")
    return (
        Group.objects.filter(
            name=role.value,
            user=user,
            permissions__content_type__app_label=app_label,
            permissions__content_type__model=model,
            permissions__codename=codename,
        )
        .exists()
    )


def visible_clients_for(user) -> QuerySet[Client]:
    """Return the Client records visible to the supplied user.

    Owner and Receptionist roles may view all clients; OT users may view
    only active clients assigned to their resolved Therapist. Every other
    case — missing, anonymous, unsaved, inactive or superuser accounts,
    missing or ambiguous business roles, or a recognised Group lacking the
    ``clinic.view_client`` model permission — returns an empty QuerySet.
    This is a default-deny selector: it never falls back to
    ``Client.objects.all()``.
    """
    if (
        user is None
        or user.pk is None
        or getattr(getattr(user, "_state", None), "adding", True)
    ):
        return Client.objects.none()

    role = resolve_business_role(user)
    if role is None:
        return Client.objects.none()

    if _VIEW_CLIENT_PERMISSION not in get_role_permissions(role):
        return Client.objects.none()
    if not _has_role_permission(user, role, _VIEW_CLIENT_PERMISSION):
        return Client.objects.none()

    if role in (Role.OWNER, Role.RECEPTIONIST):
        return Client.objects.all()

    if role is Role.OT:
        therapist = resolve_therapist(user)
        if therapist is None:
            return Client.objects.none()
        return Client.objects.filter(
            assigned_therapist_id=therapist.pk,
            status=Client.Status.ACTIVE,
        )

    return Client.objects.none()
