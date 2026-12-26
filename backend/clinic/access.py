"""Business-role resolution for clinic authorisation decisions."""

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
