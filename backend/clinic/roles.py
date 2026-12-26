"""Centralised clinic business roles and model-level permissions.

Role definitions map to Django's built-in Group and Permission architecture,
but this module does not create database groups or users. Permissions are
model-level only; they do not enforce object-level access. Object-level
restrictions for OT access to individual client and appointment records will
be implemented in a later task.
"""

from enum import StrEnum
from types import MappingProxyType

__all__ = ["Role", "get_role_permissions"]


class Role(StrEnum):
    """Business role names intended for use as Django Group names."""

    OWNER = "Owner"
    RECEPTIONIST = "Receptionist"
    OT = "OT"


_ROLE_PERMISSIONS = MappingProxyType(
    {
        Role.OWNER: frozenset(
            {
                "clinic.view_site",
                "clinic.add_site",
                "clinic.change_site",
                "clinic.view_room",
                "clinic.add_room",
                "clinic.change_room",
                "clinic.view_therapist",
                "clinic.add_therapist",
                "clinic.change_therapist",
                "clinic.view_client",
                "clinic.add_client",
                "clinic.change_client",
                "clinic.view_guardian",
                "clinic.add_guardian",
                "clinic.change_guardian",
                "clinic.view_clientguardian",
                "clinic.add_clientguardian",
                "clinic.change_clientguardian",
                "clinic.view_appointment",
                "clinic.add_appointment",
                "clinic.change_appointment",
                "clinic.view_waitlistentry",
                "clinic.add_waitlistentry",
                "clinic.change_waitlistentry",
            }
        ),
        Role.RECEPTIONIST: frozenset(
            {
                "clinic.view_site",
                "clinic.view_room",
                "clinic.view_therapist",
                "clinic.view_client",
                "clinic.add_client",
                "clinic.change_client",
                "clinic.view_guardian",
                "clinic.add_guardian",
                "clinic.change_guardian",
                "clinic.view_clientguardian",
                "clinic.add_clientguardian",
                "clinic.change_clientguardian",
                "clinic.view_appointment",
                "clinic.add_appointment",
                "clinic.change_appointment",
                "clinic.view_waitlistentry",
                "clinic.add_waitlistentry",
                "clinic.change_waitlistentry",
            }
        ),
        Role.OT: frozenset(
            {
                "clinic.view_site",
                "clinic.view_room",
                "clinic.view_therapist",
                "clinic.view_client",
                "clinic.view_guardian",
                "clinic.view_clientguardian",
                "clinic.view_appointment",
                "clinic.add_appointment",
                "clinic.change_appointment",
            }
        ),
    }
)


def get_role_permissions(role: Role | str) -> frozenset[str]:
    """Return the immutable model-level permission set for a clinic role.

    Accepts a Role member or its exact string name. Unknown roles, including
    differently cased names, raise ValueError rather than granting anything.
    This function performs no database access.
    """

    if isinstance(role, Role):
        role_member = role
    elif isinstance(role, str):
        try:
            role_member = Role(role)
        except ValueError as exc:
            raise ValueError(f"Unknown clinic role: {role!r}") from exc
    else:
        raise ValueError(f"Unknown clinic role: {role!r}")

    return _ROLE_PERMISSIONS[role_member]
