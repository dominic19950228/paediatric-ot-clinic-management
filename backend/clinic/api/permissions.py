"""DRF permission classes for clinic workspace eligibility."""

from rest_framework.permissions import BasePermission

from clinic.access import resolve_effective_role
from clinic.selectors import (
    can_view_client_profile,
    can_view_daily_appointments,
)


class HasClinicWorkspaceAccess(BasePermission):
    """Allow users with an eligible clinic workspace role.

    Workspace eligibility alone does not grant access to individual clinic
    records; those require separate object and record-level permissions.
    """

    def has_permission(self, request, view) -> bool:
        return resolve_effective_role(request.user) is not None


class HasDailyAppointmentReadAccess(BasePermission):
    """Allow users eligible to read the daily appointments endpoint.

    Endpoint eligibility does not grant access to individual clinic records;
    those remain scoped by the appointment selector.
    """

    def has_permission(self, request, view) -> bool:
        return can_view_daily_appointments(request.user)


class HasClientProfileReadAccess(BasePermission):
    """Allow users eligible to read the client profile endpoint.

    Endpoint eligibility does not grant access to individual clients or
    their contacts; those remain scoped by ``client_profiles_for``.
    """

    def has_permission(self, request, view) -> bool:
        return can_view_client_profile(request.user)
