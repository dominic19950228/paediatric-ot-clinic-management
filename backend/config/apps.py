"""Django app configuration for the project config package."""

from django.contrib.admin.apps import AdminConfig


class SuperuserOnlyAdminConfig(AdminConfig):
    """Admin configuration using the superuser-only default site.

    Setting ``default_site`` makes Django instantiate
    ``SuperuserOnlyAdminSite`` as ``admin.site`` while preserving the
    automatic Admin module discovery and model registration performed by
    ``AdminConfig``.
    """

    default_site = "config.admin_site.SuperuserOnlyAdminSite"
