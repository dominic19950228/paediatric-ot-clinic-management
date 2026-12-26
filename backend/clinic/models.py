"""Database models for the Paediatric OT Clinic Management System."""
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Site(models.Model):
    """A clinic location, identified externally by its code (for example S1)."""

    code = models.CharField(max_length=20, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code


class Room(models.Model):
    """A treatment room belonging to a site (for example R1)."""

    code = models.CharField(max_length=20, unique=True)
    site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name="rooms",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} ({self.site.code})"


class Therapist(models.Model):
    """An occupational therapist, optionally linked to a Django auth user."""

    code = models.CharField(max_length=20, unique=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="therapist_profile",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        if self.user_id:
            return f"{self.code} - {self.user.get_username()}"
        return self.code


class Client(models.Model):
    """A child or young person receiving, or waiting for, OT services."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        WAITING = "waiting", "Waiting"
        INACTIVE = "inactive", "Inactive"

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    dob = models.DateField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    assigned_therapist = models.ForeignKey(
        Therapist,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="clients",
    )
    guardians = models.ManyToManyField(
        "Guardian",
        through="ClientGuardian",
        related_name="clients",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.name}"


class Guardian(models.Model):
    """A parent or carer who may be linked to one or more clients."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    email = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.name}"


class ClientGuardian(models.Model):
    """Explicit relationship between a client and a guardian."""

    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name="guardian_links",
    )
    guardian = models.ForeignKey(
        Guardian,
        on_delete=models.CASCADE,
        related_name="client_links",
    )
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["client__code", "guardian__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["client", "guardian"],
                name="unique_client_guardian",
            ),
            models.UniqueConstraint(
                fields=["client"],
                condition=Q(is_primary=True),
                name="one_primary_guardian_per_client",
            ),
        ]

    def __str__(self):
        role = "primary" if self.is_primary else "secondary"
        return f"{self.client.code} - {self.guardian.code} ({role})"


class Appointment(models.Model):
    """A booked appointment for a client with a therapist in a room."""

    class Status(models.TextChoices):
        SCHEDULED = "Scheduled", "Scheduled"
        CONFIRMED = "Confirmed", "Confirmed"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"
        NO_SHOW = "NoShow", "NoShow"

    code = models.CharField(max_length=20, unique=True)
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    therapist = models.ForeignKey(
        Therapist,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    start = models.DateTimeField()
    end = models.DateTimeField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SCHEDULED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start", "code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end__gt=F("start")),
                name="appointment_end_after_start",
            ),
        ]

    def __str__(self):
        try:
            client_code = self.client.code
        except ObjectDoesNotExist:
            client_code = "unassigned"
        if self.start is None:
            return f"{self.code} - {client_code} @ (start not set)"
        local_start = timezone.localtime(self.start)
        return f"{self.code} - {client_code} @ {local_start:%Y-%m-%d %H:%M}"


class WaitlistEntry(models.Model):
    """A client's preference for a future appointment slot."""

    class Status(models.TextChoices):
        WAITING = "Waiting", "Waiting"
        PAUSED = "Paused", "Paused"
        BOOKED = "Booked", "Booked"
        WITHDRAWN = "Withdrawn", "Withdrawn"

    code = models.CharField(max_length=20, unique=True)
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="waitlist_entries",
    )
    preferred_site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name="waitlist_entries",
    )
    iso_weekday = models.PositiveSmallIntegerField()
    from_hour = models.PositiveSmallIntegerField()
    to_hour = models.PositiveSmallIntegerField()
    minutes = models.PositiveSmallIntegerField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.WAITING,
    )
    enquired = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["enquired", "code"]
        verbose_name_plural = "waitlist entries"
        constraints = [
            models.CheckConstraint(
                condition=Q(iso_weekday__gte=1, iso_weekday__lte=7),
                name="waitlist_iso_weekday_1_7",
            ),
            models.CheckConstraint(
                condition=Q(
                    from_hour__gte=0,
                    from_hour__lt=F("to_hour"),
                    to_hour__lte=24,
                ),
                name="waitlist_hours_valid",
            ),
            models.CheckConstraint(
                condition=Q(minutes__gt=0),
                name="waitlist_minutes_positive",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.client.code} ({self.status})"
