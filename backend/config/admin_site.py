"""Custom Django Admin site restricted to active staff superusers."""

from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError


class SuperuserAdminAuthenticationForm(AdminAuthenticationForm):
    """Admin login form that additionally requires superuser status.

    Non-superuser accounts receive the same generic invalid-login error
    as incorrect credentials, so the form does not reveal whether the
    account exists, whether the password was correct, or whether the
    account simply lacks superuser privileges.
    """

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise ValidationError(
                self.error_messages["invalid_login"],
                code="invalid_login",
                params={
                    "username": self.username_field.verbose_name,
                },
            )


class SuperuserOnlyAdminSite(AdminSite):
    """Admin site reserved for active staff superusers.

    Django Admin is an internal system-administration interface; the
    clinic business roles (Owner, Receptionist, OT) are managed through
    the REST API and must not grant Admin access on their own.
    """

    login_form = SuperuserAdminAuthenticationForm

    def has_permission(self, request):
        return (
            super().has_permission(request)
            and request.user.is_superuser
        )
