"""DRF permission classes for clinic workspace eligibility."""

from rest_framework.permissions import BasePermission

from clinic.access import resolve_effective_role


class HasClinicWorkspaceAccess(BasePermission):
    """Allow users with an eligible clinic workspace role.

    Workspace eligibility alone does not grant access to individual clinic
    records; those require separate object and record-level permissions.
    """

    def has_permission(self, request, view) -> bool:
        return resolve_effective_role(request.user) is not None
