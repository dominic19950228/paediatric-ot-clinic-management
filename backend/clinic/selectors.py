"""Permission-aware QuerySet selectors for clinic records."""

from django.contrib.auth.models import Group
from django.db.models import CharField, OuterRef, Prefetch, QuerySet, Subquery

from .access import (
    resolve_business_role,
    resolve_effective_role,
    resolve_therapist,
)
from .models import (
    Appointment,
    Client,
    ClientGuardian,
    Guardian,
    Room,
    Site,
    Therapist,
    WaitlistEntry,
)
from .roles import Role, get_role_permissions

_VIEW_CLIENT_PERMISSION = "clinic.view_client"
_VIEW_GUARDIAN_PERMISSION = "clinic.view_guardian"
_VIEW_CLIENTGUARDIAN_PERMISSION = "clinic.view_clientguardian"
_VIEW_APPOINTMENT_PERMISSION = "clinic.view_appointment"
_VIEW_WAITLISTENTRY_PERMISSION = "clinic.view_waitlistentry"
_VIEW_SITE_PERMISSION = "clinic.view_site"
_VIEW_ROOM_PERMISSION = "clinic.view_room"
_VIEW_THERAPIST_PERMISSION = "clinic.view_therapist"

_REFERENCE_DATA_PERMISSIONS = frozenset(
    {
        _VIEW_SITE_PERMISSION,
        _VIEW_ROOM_PERMISSION,
        _VIEW_THERAPIST_PERMISSION,
    }
)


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


def can_view_daily_appointments(user) -> bool:
    """Return whether the user may access the daily appointments endpoint.

    Requires an effective clinic workspace role whose role definition and
    matching business Group both grant ``clinic.view_appointment`` and
    ``clinic.view_client``. Endpoint eligibility does not determine which
    individual appointments are visible; record visibility is still scoped
    separately by ``visible_appointments_for``.
    """
    role = resolve_effective_role(user)
    if role is None:
        return False

    required_permissions = (
        _VIEW_APPOINTMENT_PERMISSION,
        _VIEW_CLIENT_PERMISSION,
    )
    role_permissions = get_role_permissions(role)
    if not all(
        permission in role_permissions
        for permission in required_permissions
    ):
        return False
    return all(
        _has_role_permission(user, role, permission)
        for permission in required_permissions
    )


def can_view_client_profile(user) -> bool:
    """Return whether the user may access the client profile endpoint.

    Requires an effective clinic workspace role whose role definition and
    matching business Group both grant ``clinic.view_client``,
    ``clinic.view_guardian`` and ``clinic.view_clientguardian``. Endpoint
    eligibility does not determine which clients are visible; record scope
    is still applied separately by ``client_profiles_for``.
    """
    role = resolve_effective_role(user)
    if role is None:
        return False

    required_permissions = (
        _VIEW_CLIENT_PERMISSION,
        _VIEW_GUARDIAN_PERMISSION,
        _VIEW_CLIENTGUARDIAN_PERMISSION,
    )
    role_permissions = get_role_permissions(role)
    if not all(
        permission in role_permissions
        for permission in required_permissions
    ):
        return False
    return all(
        _has_role_permission(user, role, permission)
        for permission in required_permissions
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


def visible_guardians_for(user) -> QuerySet[Guardian]:
    """Return the Guardian records visible to the supplied user.

    Owner and Receptionist roles may view all guardians. OT users may view
    only guardians linked through ``ClientGuardian`` to at least one Client
    already visible to them via ``visible_clients_for``; this requires the
    recognised OT Group to hold both ``clinic.view_guardian`` and
    ``clinic.view_clientguardian``. Guardians appear at most once because
    the permitted IDs are selected through an ``IN`` subquery. Every other
    case returns an empty QuerySet (default deny).
    """
    if (
        user is None
        or user.pk is None
        or getattr(getattr(user, "_state", None), "adding", True)
    ):
        return Guardian.objects.none()

    role = resolve_business_role(user)
    if role is None:
        return Guardian.objects.none()

    if _VIEW_GUARDIAN_PERMISSION not in get_role_permissions(role):
        return Guardian.objects.none()
    if not _has_role_permission(user, role, _VIEW_GUARDIAN_PERMISSION):
        return Guardian.objects.none()

    if role in (Role.OWNER, Role.RECEPTIONIST):
        return Guardian.objects.all()

    if role is Role.OT:
        if (
            _VIEW_CLIENTGUARDIAN_PERMISSION
            not in get_role_permissions(role)
        ):
            return Guardian.objects.none()
        if not _has_role_permission(
            user, role, _VIEW_CLIENTGUARDIAN_PERMISSION
        ):
            return Guardian.objects.none()

        visible_clients = visible_clients_for(user)
        guardian_ids = ClientGuardian.objects.filter(
            client_id__in=visible_clients.values("pk")
        ).values("guardian_id")
        return Guardian.objects.filter(pk__in=guardian_ids)

    return Guardian.objects.none()


def visible_client_guardians_for(user) -> QuerySet[ClientGuardian]:
    """Return the ClientGuardian relationship records visible to the user.

    Every authorised role must hold ``clinic.view_clientguardian``,
    ``clinic.view_guardian`` and ``clinic.view_client``; the first two are
    validated against the recognised business Group and the last through
    ``visible_clients_for``. Relationships are filtered by their Client,
    never by Guardian visibility, so a shared Guardian cannot expose
    relationships belonging to Clients outside the user's scope. OT users
    therefore see only primary and secondary links on their own active
    assigned Clients. Every other case returns an empty QuerySet
    (default deny).
    """
    if (
        user is None
        or user.pk is None
        or getattr(getattr(user, "_state", None), "adding", True)
    ):
        return ClientGuardian.objects.none()

    role = resolve_business_role(user)
    if role is None:
        return ClientGuardian.objects.none()

    if _VIEW_CLIENTGUARDIAN_PERMISSION not in get_role_permissions(role):
        return ClientGuardian.objects.none()
    if not _has_role_permission(
        user, role, _VIEW_CLIENTGUARDIAN_PERMISSION
    ):
        return ClientGuardian.objects.none()

    if _VIEW_GUARDIAN_PERMISSION not in get_role_permissions(role):
        return ClientGuardian.objects.none()
    if not _has_role_permission(user, role, _VIEW_GUARDIAN_PERMISSION):
        return ClientGuardian.objects.none()

    visible_clients = visible_clients_for(user)
    return ClientGuardian.objects.filter(
        client_id__in=visible_clients.values("pk")
    )


def visible_appointments_for(user) -> QuerySet[Appointment]:
    """Return the Appointment records visible to the supplied user.

    Appointments are restricted to Clients authorised by
    ``visible_clients_for``, which gives Owner and Receptionist full
    Client scope. OT users must additionally satisfy both conditions:
    the Client must be visible to them and the Appointment's own
    ``therapist__user`` must be the supplied user, so appointments for
    another Therapist on a shared Client remain hidden. No status or
    date filtering is applied; every Appointment status is visible to
    otherwise authorised users. Every other case returns an empty
    QuerySet (default deny).
    """
    if (
        user is None
        or user.pk is None
        or getattr(getattr(user, "_state", None), "adding", True)
    ):
        return Appointment.objects.none()

    role = resolve_business_role(user)
    if role is None:
        return Appointment.objects.none()

    if _VIEW_APPOINTMENT_PERMISSION not in get_role_permissions(role):
        return Appointment.objects.none()
    if not _has_role_permission(user, role, _VIEW_APPOINTMENT_PERMISSION):
        return Appointment.objects.none()

    appointments = Appointment.objects.filter(
        client_id__in=visible_clients_for(user).values("pk")
    )
    if role is Role.OT:
        appointments = appointments.filter(therapist__user_id=user.pk)
    return appointments


def visible_waitlist_entries_for(user) -> QuerySet[WaitlistEntry]:
    """Return the WaitlistEntry records visible to the supplied user.

    Only Owner and Receptionist roles are eligible; OT users are rejected
    immediately after role resolution and always receive an empty
    QuerySet, regardless of any waitlist permissions they may hold.
    Eligible roles must have ``clinic.view_waitlistentry`` on their
    recognised Group, and entries are restricted to Clients authorised
    by ``visible_clients_for``. All WaitlistEntry statuses are included
    when authorised; no status, date or preference filtering is applied.
    Every other case returns an empty QuerySet (default deny).
    """
    if (
        user is None
        or user.pk is None
        or getattr(getattr(user, "_state", None), "adding", True)
    ):
        return WaitlistEntry.objects.none()

    role = resolve_business_role(user)
    if role is None or role not in (Role.OWNER, Role.RECEPTIONIST):
        return WaitlistEntry.objects.none()

    if _VIEW_WAITLISTENTRY_PERMISSION not in get_role_permissions(role):
        return WaitlistEntry.objects.none()
    if not _has_role_permission(
        user, role, _VIEW_WAITLISTENTRY_PERMISSION
    ):
        return WaitlistEntry.objects.none()

    return WaitlistEntry.objects.filter(
        client_id__in=visible_clients_for(user).values("pk")
    )


def _can_view_reference_data(user, permission: str) -> bool:
    """Check shared eligibility for Site, Room and Therapist selectors.

    Only the three recognised business roles are eligible, and OT users
    must additionally resolve to a linked Therapist profile. The requested
    permission must be defined for the role and held by its recognised
    Group in the database.
    """
    if permission not in _REFERENCE_DATA_PERMISSIONS:
        return False

    if (
        user is None
        or user.pk is None
        or getattr(getattr(user, "_state", None), "adding", True)
    ):
        return False

    role = resolve_business_role(user)
    if role is None or role not in (
        Role.OWNER,
        Role.RECEPTIONIST,
        Role.OT,
    ):
        return False

    if permission not in get_role_permissions(role):
        return False
    if not _has_role_permission(user, role, permission):
        return False

    if role is Role.OT and resolve_therapist(user) is None:
        return False

    return True


def visible_sites_for(user) -> QuerySet[Site]:
    """Return all Site records when the user may view reference data.

    Requires ``clinic.view_site`` on the recognised business Group; OT
    users must also have a linked Therapist profile. Otherwise returns an
    empty QuerySet (default deny).
    """
    if not _can_view_reference_data(user, _VIEW_SITE_PERMISSION):
        return Site.objects.none()
    return Site.objects.all()


def visible_rooms_for(user) -> QuerySet[Room]:
    """Return all Room records when the user may view reference data.

    Requires ``clinic.view_room`` on the recognised business Group; OT
    users must also have a linked Therapist profile. Otherwise returns an
    empty QuerySet (default deny).
    """
    if not _can_view_reference_data(user, _VIEW_ROOM_PERMISSION):
        return Room.objects.none()
    return Room.objects.all()


def visible_therapists_for(user) -> QuerySet[Therapist]:
    """Return all Therapist records when the user may view reference data.

    Requires ``clinic.view_therapist`` on the recognised business Group;
    OT users must also have a linked Therapist profile. All Therapist
    records are visible to authorised users, including unlinked profiles.
    Otherwise returns an empty QuerySet (default deny).
    """
    if not _can_view_reference_data(user, _VIEW_THERAPIST_PERMISSION):
        return Therapist.objects.none()
    return Therapist.objects.all()


def client_profiles_for(user) -> QuerySet[Client]:
    """Prepare visible clients for profile API serialization.

    Record visibility is inherited from ``visible_clients_for``. The assigned
    therapist code is annotated only from the user's permission-scoped
    therapist queryset, producing SQL NULL when unassigned or unavailable.
    Visible guardian links are prefetched for each client in display order
    and exposed as ``visible_contacts``.
    """
    visible_assigned_therapist_code = Subquery(
        visible_therapists_for(user)
        .filter(pk=OuterRef("assigned_therapist_id"))
        .values("code")[:1],
        output_field=CharField(max_length=20),
    )
    visible_contacts = (
        visible_client_guardians_for(user)
        .filter(guardian_id__in=visible_guardians_for(user).values("pk"))
        .select_related("guardian")
        .order_by("-is_primary", "guardian__code")
    )
    return (
        visible_clients_for(user)
        .annotate(
            visible_assigned_therapist_code=visible_assigned_therapist_code
        )
        .prefetch_related(
            Prefetch(
                "guardian_links",
                queryset=visible_contacts,
                to_attr="visible_contacts",
            )
        )
    )


def daily_appointments_for(user) -> QuerySet[Appointment]:
    """Prepare visible appointments for daily API serialization.

    Record visibility is inherited from ``visible_appointments_for`` and the
    client relationship is preloaded. Therapist and room codes are annotated
    only from the user's permission-scoped reference querysets, producing
    SQL NULL when unavailable while retaining every appointment. Requested
    date filtering is applied separately by the caller.
    """
    visible_therapist_code = Subquery(
        visible_therapists_for(user)
        .filter(pk=OuterRef("therapist_id"))
        .values("code")[:1],
        output_field=CharField(max_length=20),
    )
    visible_room_code = Subquery(
        visible_rooms_for(user)
        .filter(pk=OuterRef("room_id"))
        .values("code")[:1],
        output_field=CharField(max_length=20),
    )
    return (
        visible_appointments_for(user)
        .select_related("client")
        .annotate(
            visible_therapist_code=visible_therapist_code,
            visible_room_code=visible_room_code,
        )
        .order_by("start", "code")
    )
