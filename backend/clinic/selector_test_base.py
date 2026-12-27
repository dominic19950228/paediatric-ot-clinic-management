"""Shared synthetic fixtures for QuerySet permission regression tests.

This module provides ``SelectorTestBase``, a ``django.test.TestCase``
subclass whose ``setUpTestData`` builds a deterministic clinic dataset:
recognised business groups (via the ``setup_roles`` command), an
unrecognised Auditors group, ten synthetic users, reference data,
clients, guardians, client-guardian links, appointments and waitlist
entries. Subclasses use the exposed class attributes to verify the
behaviour of the selectors in ``clinic.selectors``.

The fixtures intentionally include edge cases — inactive and
superuser accounts, OT users with and without Therapist profiles,
unassigned clients, shared guardians, mismatched appointment
therapists, and waiting/inactive clients — so that access-control
tests can exercise default-deny and object-level filtering rules.
This module contains no test methods.
"""

from datetime import date, datetime, timedelta
from io import StringIO
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.core.management import call_command
from django.test import TestCase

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
from .roles import Role

User = get_user_model()

_SYDNEY = ZoneInfo("Australia/Sydney")
_APPOINTMENT_BASE = datetime(2027, 1, 5, 9, 0, tzinfo=_SYDNEY)


class SelectorTestBase(TestCase):
    """Shared deterministic fixtures for selector permission tests.

    All fixtures are created once per class inside the isolated test
    database. Subclasses must define their own expected results and
    must not derive expectations from the production selectors.
    """

    @classmethod
    def setUpTestData(cls):
        """Create the shared business groups and synthetic dataset."""
        super().setUpTestData()
        cls._create_groups()
        cls._create_users()
        cls._create_reference_data()
        cls._create_therapists()
        cls._create_clients()
        cls._create_guardians()
        cls._create_client_guardians()
        cls._create_appointments()
        cls._create_waitlist_entries()

    @classmethod
    def _create_groups(cls):
        call_command("setup_roles", stdout=StringIO())
        cls.owner_group = Group.objects.get(name=Role.OWNER.value)
        cls.receptionist_group = Group.objects.get(
            name=Role.RECEPTIONIST.value
        )
        cls.ot_group = Group.objects.get(name=Role.OT.value)
        cls.auditors_group = Group.objects.create(name="Auditors")

    @classmethod
    def _create_users(cls):
        def make_user(username, groups=(), **flags):
            user = User.objects.create_user(
                username=username, password=None, **flags
            )
            for group in groups:
                user.groups.add(group)
            return user

        cls.owner = make_user("selector-owner", groups=(cls.owner_group,))
        cls.receptionist = make_user(
            "selector-receptionist", groups=(cls.receptionist_group,)
        )
        cls.ot1_user = make_user("selector-ot1", groups=(cls.ot_group,))
        cls.ot2_user = make_user("selector-ot2", groups=(cls.ot_group,))
        cls.ot_unlinked = make_user(
            "selector-ot-unlinked", groups=(cls.ot_group,)
        )
        cls.inactive_ot = make_user(
            "selector-inactive-ot",
            groups=(cls.ot_group,),
            is_active=False,
        )
        cls.no_role = make_user("selector-no-role")
        cls.unknown_only = make_user(
            "selector-unknown-only", groups=(cls.auditors_group,)
        )
        cls.multi_role = make_user(
            "selector-multi-role",
            groups=(cls.owner_group, cls.ot_group),
        )
        cls.superuser = User.objects.create_superuser(
            username="selector-superuser", password=None
        )
        cls.anonymous = AnonymousUser()

    @classmethod
    def _create_reference_data(cls):
        cls.s1 = Site.objects.create(code="S1")
        cls.s2 = Site.objects.create(code="S2")
        cls.r1 = Room.objects.create(code="R1", site=cls.s1)
        cls.r2 = Room.objects.create(code="R2", site=cls.s1)
        cls.r3 = Room.objects.create(code="R3", site=cls.s2)

    @classmethod
    def _create_therapists(cls):
        cls.ot1 = Therapist.objects.create(
            code="OT1", user=cls.ot1_user
        )
        cls.ot2 = Therapist.objects.create(
            code="OT2", user=cls.ot2_user
        )
        cls.ot3 = Therapist.objects.create(code="OT3")
        cls.ot4 = Therapist.objects.create(
            code="OT4", user=cls.inactive_ot
        )

    @classmethod
    def _create_clients(cls):
        status = Client.Status
        rows = [
            ("c01", "C01", "Oliver", status.ACTIVE, cls.ot1),
            ("c02", "C02", "Amelia", status.ACTIVE, cls.ot1),
            ("c03", "C03", "Jack", status.ACTIVE, cls.ot2),
            ("c04", "C04", "Emily", status.ACTIVE, cls.ot2),
            ("c05", "C05", "Noah", status.WAITING, None),
            ("c06", "C06", "Lucas", status.INACTIVE, cls.ot1),
            ("c07", "C07", "Mia", status.WAITING, cls.ot1),
            ("c08", "C08", "Ethan", status.ACTIVE, None),
            ("c09", "C09", "Isla", status.ACTIVE, cls.ot3),
            ("c10", "C10", "Henry", status.ACTIVE, cls.ot4),
        ]
        for attr, code, name, client_status, therapist in rows:
            setattr(
                cls,
                attr,
                Client.objects.create(
                    code=code,
                    name=name,
                    dob=date(2018, 1, 1) + timedelta(days=int(code[1:])),
                    status=client_status,
                    assigned_therapist=therapist,
                ),
            )

    @classmethod
    def _create_guardians(cls):
        names = [
            ("g01", "G01", "Sarah"),
            ("g02", "G02", "David"),
            ("g03", "G03", "Emma"),
            ("g04", "G04", "James"),
            ("g05", "G05", "Olivia"),
            ("g06", "G06", "William"),
            ("g07", "G07", "Sophia"),
            ("g08", "G08", "Benjamin"),
            ("g09", "G09", "Charlotte"),
            ("g10", "G10", "Mason"),
        ]
        for attr, code, name in names:
            setattr(
                cls,
                attr,
                Guardian.objects.create(
                    code=code,
                    name=name,
                    email=f"guardian{code[1:]}@example.invalid",
                ),
            )

    @classmethod
    def _create_client_guardians(cls):
        rows = [
            ("cg01", cls.c01, cls.g01, True),
            ("cg02", cls.c01, cls.g02, False),
            ("cg03", cls.c01, cls.g03, False),
            ("cg04", cls.c02, cls.g03, True),
            ("cg05", cls.c03, cls.g01, False),
            ("cg06", cls.c03, cls.g02, True),
            ("cg07", cls.c04, cls.g04, True),
            ("cg08", cls.c05, cls.g05, True),
            ("cg09", cls.c06, cls.g06, True),
            ("cg10", cls.c07, cls.g07, True),
            ("cg11", cls.c08, cls.g08, True),
            ("cg12", cls.c09, cls.g09, True),
            ("cg13", cls.c10, cls.g09, True),
        ]
        for attr, client, guardian, is_primary in rows:
            setattr(
                cls,
                attr,
                ClientGuardian.objects.create(
                    client=client,
                    guardian=guardian,
                    is_primary=is_primary,
                ),
            )

    @classmethod
    def _create_appointments(cls):
        status = Appointment.Status
        rows = [
            ("a01", "A01", cls.c01, cls.ot1, cls.r1, status.SCHEDULED),
            ("a02", "A02", cls.c01, cls.ot1, cls.r2, status.CONFIRMED),
            ("a03", "A03", cls.c01, cls.ot1, cls.r1, status.COMPLETED),
            ("a04", "A04", cls.c01, cls.ot1, cls.r3, status.CANCELLED),
            ("a05", "A05", cls.c02, cls.ot1, cls.r2, status.NO_SHOW),
            ("a06", "A06", cls.c03, cls.ot2, cls.r1, status.SCHEDULED),
            ("a07", "A07", cls.c04, cls.ot2, cls.r2, status.CONFIRMED),
            ("a08", "A08", cls.c01, cls.ot2, cls.r1, status.COMPLETED),
            ("a09", "A09", cls.c03, cls.ot1, cls.r3, status.COMPLETED),
            ("a10", "A10", cls.c05, cls.ot1, cls.r2, status.SCHEDULED),
            ("a11", "A11", cls.c06, cls.ot1, cls.r1, status.COMPLETED),
            ("a12", "A12", cls.c07, cls.ot1, cls.r3, status.SCHEDULED),
            ("a13", "A13", cls.c08, cls.ot2, cls.r2, status.CONFIRMED),
            ("a14", "A14", cls.c09, cls.ot3, cls.r1, status.SCHEDULED),
            ("a15", "A15", cls.c10, cls.ot4, cls.r3, status.COMPLETED),
        ]
        for index, (attr, code, client, therapist, room, appt_status) in enumerate(
            rows, start=1
        ):
            start = _APPOINTMENT_BASE + timedelta(days=index - 1)
            setattr(
                cls,
                attr,
                Appointment.objects.create(
                    code=code,
                    client=client,
                    therapist=therapist,
                    room=room,
                    start=start,
                    end=start + timedelta(minutes=60),
                    status=appt_status,
                ),
            )

    @classmethod
    def _create_waitlist_entries(cls):
        status = WaitlistEntry.Status
        rows = [
            ("w01", "W01", cls.c05, status.WAITING, cls.s1, 1, 9, 12, 60, date(2027, 1, 4)),
            ("w02", "W02", cls.c07, status.WAITING, cls.s1, 3, 10, 13, 90, date(2027, 1, 6)),
            ("w03", "W03", cls.c01, status.WAITING, cls.s2, 5, 14, 17, 120, date(2027, 1, 8)),
            ("w04", "W04", cls.c01, status.PAUSED, cls.s1, 2, 9, 11, 60, date(2027, 1, 10)),
            ("w05", "W05", cls.c03, status.BOOKED, cls.s1, 4, 8, 12, 180, date(2027, 1, 12)),
            ("w06", "W06", cls.c06, status.WITHDRAWN, cls.s2, 6, 13, 16, 90, date(2027, 1, 14)),
            ("w07", "W07", cls.c08, status.WAITING, cls.s2, 7, 9, 12, 60, date(2027, 1, 16)),
            ("w08", "W08", cls.c10, status.PAUSED, cls.s1, 1, 15, 18, 120, date(2027, 1, 18)),
        ]
        for (
            attr,
            code,
            client,
            entry_status,
            site,
            iso_weekday,
            from_hour,
            to_hour,
            minutes,
            enquired,
        ) in rows:
            setattr(
                cls,
                attr,
                WaitlistEntry.objects.create(
                    code=code,
                    client=client,
                    preferred_site=site,
                    iso_weekday=iso_weekday,
                    from_hour=from_hour,
                    to_hour=to_hour,
                    minutes=minutes,
                    status=entry_status,
                    enquired=enquired,
                ),
            )
