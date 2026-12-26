"""Django Admin configuration for the clinic application."""
from django.contrib import admin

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

admin.site.site_header = "OT Clinic Manager"
admin.site.site_title = "OT Clinic Manager"
admin.site.index_title = "Practice Administration"


class SelectRelatedFieldListFilter(admin.RelatedFieldListFilter):
    """RelatedFieldListFilter that preloads relations used by related __str__."""

    select_related = ()

    def field_choices(self, field, request, model_admin):
        ordering = self.field_admin_ordering(field, request, model_admin)
        queryset = field.remote_field.model._default_manager.complex_filter(
            field.get_limit_choices_to()
        )
        if self.select_related:
            queryset = queryset.select_related(*self.select_related)
        if ordering:
            queryset = queryset.order_by(*ordering)
        return [(obj.pk, str(obj)) for obj in queryset]


class TherapistRelatedFieldListFilter(SelectRelatedFieldListFilter):
    """Preload the linked auth user used by Therapist.__str__."""

    select_related = ("user",)


class RoomRelatedFieldListFilter(SelectRelatedFieldListFilter):
    """Preload the site used by Room.__str__."""

    select_related = ("site",)


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = ("code", "created_at", "updated_at")
    search_fields = ("code",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("code", "site")
    search_fields = ("code", "site__code")
    list_filter = ("site",)
    list_select_related = ("site",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(Therapist)
class TherapistAdmin(admin.ModelAdmin):
    list_display = ("code", "user")
    search_fields = ("code", "user__username")
    list_select_related = ("user",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


class ClientGuardianInline(admin.TabularInline):
    model = ClientGuardian
    extra = 0
    fields = ("guardian", "is_primary", "created_at", "updated_at")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "dob", "status", "assigned_therapist")
    search_fields = ("code", "name")
    list_filter = (
        "status",
        ("assigned_therapist", TherapistRelatedFieldListFilter),
    )
    list_select_related = ("assigned_therapist", "assigned_therapist__user")
    exclude = ("guardians",)
    inlines = (ClientGuardianInline,)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(Guardian)
class GuardianAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "email")
    search_fields = ("code", "name", "email")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(ClientGuardian)
class ClientGuardianAdmin(admin.ModelAdmin):
    list_display = ("client", "guardian", "is_primary")
    list_filter = ("is_primary",)
    search_fields = (
        "client__code",
        "client__name",
        "guardian__code",
        "guardian__name",
    )
    list_select_related = ("client", "guardian")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "client",
        "therapist",
        "room",
        "start",
        "end",
        "status",
    )
    list_filter = (
        "status",
        ("therapist", TherapistRelatedFieldListFilter),
        ("room", RoomRelatedFieldListFilter),
        "start",
    )
    search_fields = ("code", "client__code", "client__name")
    date_hierarchy = "start"
    ordering = ("-start",)
    list_select_related = (
        "client",
        "therapist",
        "therapist__user",
        "room",
        "room__site",
    )
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25


@admin.register(WaitlistEntry)
class WaitlistEntryAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "client",
        "preferred_site",
        "iso_weekday",
        "from_hour",
        "to_hour",
        "minutes",
        "status",
        "enquired",
    )
    list_filter = ("status", "preferred_site", "iso_weekday")
    search_fields = ("client__code", "client__name")
    ordering = ("enquired",)
    list_select_related = ("client", "preferred_site")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
