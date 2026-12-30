"""Business-role and therapist-identity resolution for authorisation."""

from .models import Therapist
from .roles import Role


def resolve_business_role(user) -> Role | None:
    """Resolve the single recognised clinic business role for a user.

    Returns None when the user is missing, unauthenticated, inactive or a
    superuser, when no recognised business group is present, or when more
    than one distinct recognised business role is present. Group names are
    matched exactly and case-sensitively against ``Role`` values; unrecognised
    groups are ignored. ``is_staff`` is deliberately not consulted because it
    is a Django administration flag, not a business role.

    Identifying a role alone does not grant access to business data; this
    helper only reports which single business role applies, if any.
    """
    if (
        user is None
        or not user.is_authenticated
        or not user.is_active
        or user.is_superuser
    ):
        return None

    recognised_names = {role.value for role in Role}
    matched = {
        name
        for name in user.groups.values_list("name", flat=True)
        if name in recognised_names
    }

    if len(matched) != 1:
        return None
    return Role(next(iter(matched)))


def resolve_therapist(user) -> Therapist | None:
    """Resolve the Therapist profile linked to an eligible OT user.

    Returns None for missing or unsaved users and for any user whose
    resolved business role is not exactly ``Role.OT``. For an eligible OT
    user, the Therapist record is looked up fresh by ``user_id`` on every
    call, so relationship changes are reflected without refreshing the
    User instance and the cached ``therapist_profile`` relation is never
    relied upon.

    This helper resolves therapist identity only; it does not by itself
    grant permission to access clinic records.
    """
    if (
        user is None
        or user.pk is None
        or getattr(getattr(user, "_state", None), "adding", True)
    ):
        return None
    if resolve_business_role(user) is not Role.OT:
        return None
    return Therapist.objects.filter(user_id=user.pk).first()


def resolve_effective_role(user) -> Role | None:
    """Determine a user's eligible clinic workspace role.

    Returns the user's single recognised business role when they are active,
    not a superuser, and (for OTs) linked to an existing Therapist profile.
    Eligibility alone does not grant access to individual clinic records.
    """
    role = resolve_business_role(user)
    if role is None:
        return None
    if role is Role.OT and resolve_therapist(user) is None:
        return None
    if role in (Role.OWNER, Role.RECEPTIONIST, Role.OT):
        return role
    return None
