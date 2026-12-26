from datetime import date, datetime, timedelta, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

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


class TherapistModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="therapist_user_one",
            password="test-only-password",
        )

    def test_therapist_can_exist_without_linked_auth_user(self):
        therapist = Therapist.objects.create(code="OT1")

        stored = Therapist.objects.get(pk=therapist.pk)

        self.assertIsNone(stored.user)
        self.assertIsNone(stored.user_id)

    def test_therapist_can_be_linked_to_auth_user(self):
        therapist = Therapist.objects.create(code="OT1", user=self.user)

        stored = Therapist.objects.select_related("user").get(pk=therapist.pk)

        self.assertEqual(stored.user, self.user)
        self.assertEqual(stored.user_id, self.user.pk)
        self.assertEqual(self.user.therapist_profile.pk, stored.pk)

    def test_two_therapists_cannot_share_same_auth_user(self):
        Therapist.objects.create(code="OT1", user=self.user)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Therapist.objects.create(code="OT2", user=self.user)

        self.assertEqual(Therapist.objects.filter(user=self.user).count(), 1)
        self.assertFalse(Therapist.objects.filter(code="OT2").exists())

    def test_deleting_auth_user_keeps_therapist_unlinked(self):
        therapist = Therapist.objects.create(code="OT1", user=self.user)

        self.user.delete()

        stored = Therapist.objects.get(pk=therapist.pk)
        self.assertIsNone(stored.user)
        self.assertIsNone(stored.user_id)


class ClientModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.therapist = Therapist.objects.create(code="OT1")

    def test_client_can_be_created_without_assigned_therapist(self):
        client = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
        )

        stored = Client.objects.get(pk=client.pk)

        self.assertIsNone(stored.assigned_therapist)
        self.assertIsNone(stored.assigned_therapist_id)
        self.assertEqual(stored.dob, date(2018, 5, 14))
        self.assertEqual(stored.status, Client.Status.ACTIVE)

    def test_client_can_be_assigned_to_therapist(self):
        client = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
            assigned_therapist=self.therapist,
        )

        stored = Client.objects.select_related("assigned_therapist").get(pk=client.pk)

        self.assertEqual(stored.assigned_therapist, self.therapist)
        self.assertEqual(stored.assigned_therapist_id, self.therapist.pk)
        self.assertEqual(
            list(self.therapist.clients.values_list("code", flat=True)),
            ["C01"],
        )

    def test_therapist_referenced_by_client_cannot_be_deleted(self):
        client = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
            assigned_therapist=self.therapist,
        )

        with self.assertRaises(ProtectedError):
            self.therapist.delete()

        self.assertTrue(Therapist.objects.filter(pk=self.therapist.pk).exists())
        self.assertEqual(
            Client.objects.get(pk=client.pk).assigned_therapist_id,
            self.therapist.pk,
        )

    def test_invalid_client_status_is_rejected_by_full_clean(self):
        client = Client(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
            status="archived",
        )

        with self.assertRaises(ValidationError) as raised:
            client.full_clean()

        self.assertIn("status", raised.exception.message_dict)
        self.assertFalse(Client.objects.filter(code="C01").exists())


class ClientGuardianModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_one = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2017, 2, 2),
        )
        cls.client_two = Client.objects.create(
            code="C02",
            name="Client Two",
            dob=date(2018, 3, 3),
        )
        cls.guardian_one = Guardian.objects.create(
            code="G01",
            name="Guardian One",
            email="guardian.one@example.invalid",
        )
        cls.guardian_two = Guardian.objects.create(
            code="G02",
            name="Guardian Two",
            email="guardian.two@example.invalid",
        )
        cls.guardian_three = Guardian.objects.create(
            code="G03",
            name="Guardian Three",
            email="guardian.three@example.invalid",
        )

    def test_one_guardian_can_be_associated_with_multiple_clients(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=self.client_two,
            guardian=self.guardian_one,
            is_primary=True,
        )

        self.assertEqual(self.guardian_one.clients.count(), 2)
        self.assertCountEqual(
            self.guardian_one.clients.values_list("code", flat=True),
            ["C01", "C02"],
        )
        self.assertEqual(self.guardian_one.client_links.count(), 2)

    def test_one_client_can_have_multiple_guardians(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_two,
            is_primary=False,
        )

        self.assertEqual(self.client_one.guardians.count(), 2)
        self.assertCountEqual(
            self.client_one.guardians.values_list("code", flat=True),
            ["G01", "G02"],
        )
        self.assertEqual(self.client_one.guardian_links.count(), 2)

    def test_duplicate_client_guardian_pair_is_rejected_by_database(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=False,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ClientGuardian.objects.create(
                    client=self.client_one,
                    guardian=self.guardian_one,
                    is_primary=False,
                )

        self.assertEqual(
            ClientGuardian.objects.filter(
                client=self.client_one,
                guardian=self.guardian_one,
            ).count(),
            1,
        )

    def test_client_cannot_have_two_primary_guardians(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ClientGuardian.objects.create(
                    client=self.client_one,
                    guardian=self.guardian_two,
                    is_primary=True,
                )

        self.assertEqual(
            ClientGuardian.objects.filter(
                client=self.client_one,
                is_primary=True,
            ).count(),
            1,
        )
        self.assertFalse(
            ClientGuardian.objects.filter(
                client=self.client_one,
                guardian=self.guardian_two,
            ).exists()
        )

    def test_client_can_have_one_primary_and_multiple_secondary_guardians(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_two,
            is_primary=False,
        )
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_three,
            is_primary=False,
        )

        links = ClientGuardian.objects.filter(client=self.client_one)

        self.assertEqual(links.count(), 3)
        self.assertEqual(links.filter(is_primary=True).count(), 1)
        self.assertEqual(links.filter(is_primary=False).count(), 2)
        self.assertEqual(
            list(
                links.filter(is_primary=True).values_list(
                    "guardian__code", flat=True
                )
            ),
            ["G01"],
        )
        self.assertCountEqual(
            links.filter(is_primary=False).values_list(
                "guardian__code", flat=True
            ),
            ["G02", "G03"],
        )

    def test_same_guardian_can_be_primary_for_different_clients(self):
        first_link = ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        second_link = ClientGuardian.objects.create(
            client=self.client_two,
            guardian=self.guardian_one,
            is_primary=True,
        )

        primary_links = ClientGuardian.objects.filter(
            guardian=self.guardian_one,
            is_primary=True,
        )

        self.assertEqual(primary_links.count(), 2)
        self.assertCountEqual(
            primary_links.values_list("client__code", flat=True),
            ["C01", "C02"],
        )
        self.assertTrue(
            ClientGuardian.objects.filter(pk=first_link.pk, is_primary=True).exists()
        )
        self.assertTrue(
            ClientGuardian.objects.filter(pk=second_link.pk, is_primary=True).exists()
        )


class ExternalCodeUniquenessTests(TestCase):
    def test_duplicate_client_code_is_rejected(self):
        Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 1, 1),
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Client.objects.create(
                    code="C01",
                    name="Client Two",
                    dob=date(2018, 2, 2),
                )

        self.assertEqual(Client.objects.filter(code="C01").count(), 1)
        self.assertEqual(Client.objects.get(code="C01").name, "Client One")

    def test_duplicate_guardian_code_is_rejected(self):
        Guardian.objects.create(
            code="G01",
            name="Guardian One",
            email="guardian.one@example.invalid",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Guardian.objects.create(
                    code="G01",
                    name="Guardian Two",
                    email="guardian.two@example.invalid",
                )

        self.assertEqual(Guardian.objects.filter(code="G01").count(), 1)
        self.assertEqual(Guardian.objects.get(code="G01").name, "Guardian One")

    def test_duplicate_therapist_code_is_rejected(self):
        Therapist.objects.create(code="OT1")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Therapist.objects.create(code="OT1")

        self.assertEqual(Therapist.objects.filter(code="OT1").count(), 1)


class AppointmentModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.site = Site.objects.create(code="S1")
        cls.room = Room.objects.create(code="R1", site=cls.site)
        cls.therapist = Therapist.objects.create(code="OT1")
        cls.client_record = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
        )
        cls.start = datetime(2027, 5, 5, 6, 0, tzinfo=dt_timezone.utc)
        cls.end = cls.start + timedelta(hours=1)

    def _create_appointment(self, **overrides):
        data = {
            "code": "A01",
            "client": self.client_record,
            "therapist": self.therapist,
            "room": self.room,
            "start": self.start,
            "end": self.end,
        }
        data.update(overrides)
        return Appointment.objects.create(**data)

    def test_valid_appointment_can_be_created_and_retrieved(self):
        appointment = self._create_appointment(status=Appointment.Status.CONFIRMED)

        stored = Appointment.objects.select_related(
            "client", "therapist", "room"
        ).get(pk=appointment.pk)

        self.assertEqual(stored.code, "A01")
        self.assertEqual(stored.client, self.client_record)
        self.assertEqual(stored.therapist, self.therapist)
        self.assertEqual(stored.room, self.room)
        self.assertEqual(stored.start, self.start)
        self.assertEqual(stored.end, self.end)
        self.assertEqual(stored.status, Appointment.Status.CONFIRMED)

    def test_default_appointment_status_is_scheduled(self):
        appointment = self._create_appointment()

        stored = Appointment.objects.get(pk=appointment.pk)

        self.assertEqual(stored.status, Appointment.Status.SCHEDULED)
        self.assertEqual(stored.status, "Scheduled")

    def test_end_equal_to_start_is_rejected_by_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._create_appointment(code="A02", end=self.start)

        self.assertFalse(Appointment.objects.filter(code="A02").exists())

    def test_end_before_start_is_rejected_by_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._create_appointment(
                    code="A02",
                    end=self.start - timedelta(minutes=30),
                )

        self.assertFalse(Appointment.objects.filter(code="A02").exists())

    def test_duplicate_appointment_codes_are_rejected(self):
        self._create_appointment(code="A01")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._create_appointment(
                    code="A01",
                    start=self.start + timedelta(hours=2),
                    end=self.end + timedelta(hours=2),
                )

        self.assertEqual(Appointment.objects.filter(code="A01").count(), 1)

    def test_invalid_appointment_status_is_rejected_by_full_clean(self):
        for invalid_status in ("Pending", "scheduled"):
            with self.subTest(status=invalid_status):
                appointment = Appointment(
                    code="A02",
                    client=self.client_record,
                    therapist=self.therapist,
                    room=self.room,
                    start=self.start,
                    end=self.end,
                    status=invalid_status,
                )

                with self.assertRaises(ValidationError) as raised:
                    appointment.full_clean()

                self.assertIn("status", raised.exception.message_dict)
                self.assertFalse(Appointment.objects.filter(code="A02").exists())

    def test_client_referenced_by_appointment_cannot_be_deleted(self):
        appointment = self._create_appointment()

        with self.assertRaises(ProtectedError) as raised:
            self.client_record.delete()

        self.assertIn(appointment, raised.exception.protected_objects)
        self.assertTrue(
            all(
                isinstance(obj, Appointment)
                for obj in raised.exception.protected_objects
            )
        )
        self.assertTrue(Client.objects.filter(pk=self.client_record.pk).exists())
        self.assertTrue(Appointment.objects.filter(pk=appointment.pk).exists())

    def test_therapist_referenced_by_appointment_cannot_be_deleted(self):
        appointment = self._create_appointment()

        with self.assertRaises(ProtectedError) as raised:
            self.therapist.delete()

        self.assertIn(appointment, raised.exception.protected_objects)
        self.assertTrue(
            all(
                isinstance(obj, Appointment)
                for obj in raised.exception.protected_objects
            )
        )
        self.assertTrue(Therapist.objects.filter(pk=self.therapist.pk).exists())
        self.assertTrue(Appointment.objects.filter(pk=appointment.pk).exists())

    def test_room_referenced_by_appointment_cannot_be_deleted(self):
        appointment = self._create_appointment()

        with self.assertRaises(ProtectedError) as raised:
            self.room.delete()

        self.assertIn(appointment, raised.exception.protected_objects)
        self.assertTrue(
            all(
                isinstance(obj, Appointment)
                for obj in raised.exception.protected_objects
            )
        )
        self.assertTrue(Room.objects.filter(pk=self.room.pk).exists())
        self.assertTrue(Appointment.objects.filter(pk=appointment.pk).exists())

    def test_appointment_datetimes_remain_timezone_aware_after_retrieval(self):
        appointment = self._create_appointment()

        stored = Appointment.objects.get(pk=appointment.pk)

        self.assertTrue(timezone.is_aware(stored.start))
        self.assertTrue(timezone.is_aware(stored.end))
        self.assertEqual(stored.start, self.start)
        self.assertEqual(stored.end, self.end)
        self.assertEqual(stored.end - stored.start, timedelta(hours=1))

    def test_str_displays_sydney_local_time_during_standard_time(self):
        appointment = self._create_appointment(
            code="A01",
            start=datetime(2027, 5, 5, 6, 0, tzinfo=dt_timezone.utc),
            end=datetime(2027, 5, 5, 7, 0, tzinfo=dt_timezone.utc),
        )

        stored = Appointment.objects.select_related("client").get(
            pk=appointment.pk
        )

        with timezone.override("Australia/Sydney"):
            display = str(stored)

        self.assertEqual(display, "A01 - C01 @ 2027-05-05 16:00")

    def test_str_displays_sydney_local_time_during_daylight_saving(self):
        appointment = self._create_appointment(
            code="A01",
            start=datetime(2027, 1, 5, 5, 0, tzinfo=dt_timezone.utc),
            end=datetime(2027, 1, 5, 6, 0, tzinfo=dt_timezone.utc),
        )

        stored = Appointment.objects.select_related("client").get(
            pk=appointment.pk
        )

        with timezone.override("Australia/Sydney"):
            display = str(stored)

        self.assertEqual(display, "A01 - C01 @ 2027-01-05 16:00")

    def test_unsaved_appointment_without_start_can_be_converted_to_string(self):
        appointment = Appointment(code="A99")

        self.assertEqual(str(appointment), "A99 - unassigned @ (start not set)")


class WaitlistEntryModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.site = Site.objects.create(code="S1")
        cls.client_record = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
        )

    def _create_waitlist_entry(self, **overrides):
        data = {
            "code": "W31",
            "client": self.client_record,
            "preferred_site": self.site,
            "iso_weekday": 3,
            "from_hour": 15,
            "to_hour": 17,
            "minutes": 60,
            "enquired": date(2027, 4, 14),
        }
        data.update(overrides)
        return WaitlistEntry.objects.create(**data)

    def test_valid_waitlist_entry_can_be_created(self):
        entry = self._create_waitlist_entry(status=WaitlistEntry.Status.PAUSED)

        stored = WaitlistEntry.objects.select_related(
            "client", "preferred_site"
        ).get(pk=entry.pk)

        self.assertEqual(stored.code, "W31")
        self.assertEqual(stored.client, self.client_record)
        self.assertEqual(stored.preferred_site, self.site)
        self.assertEqual(stored.iso_weekday, 3)
        self.assertEqual(stored.from_hour, 15)
        self.assertEqual(stored.to_hour, 17)
        self.assertEqual(stored.minutes, 60)
        self.assertEqual(stored.status, WaitlistEntry.Status.PAUSED)
        self.assertEqual(stored.enquired, date(2027, 4, 14))

    def test_default_waitlist_status_is_waiting(self):
        entry = self._create_waitlist_entry()

        stored = WaitlistEntry.objects.get(pk=entry.pk)

        self.assertEqual(stored.status, WaitlistEntry.Status.WAITING)
        self.assertEqual(stored.status, "Waiting")

    def test_iso_weekdays_1_and_7_are_accepted(self):
        for iso_weekday in (1, 7):
            with self.subTest(iso_weekday=iso_weekday):
                code = f"W{iso_weekday}"
                entry = self._create_waitlist_entry(
                    code=code,
                    iso_weekday=iso_weekday,
                )

                stored = WaitlistEntry.objects.get(pk=entry.pk)
                self.assertEqual(stored.iso_weekday, iso_weekday)

    def test_iso_weekdays_0_and_8_are_rejected(self):
        for iso_weekday in (0, 8):
            with self.subTest(iso_weekday=iso_weekday):
                code = f"W{iso_weekday}"
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        self._create_waitlist_entry(
                            code=code,
                            iso_weekday=iso_weekday,
                        )

                self.assertFalse(WaitlistEntry.objects.filter(code=code).exists())

    def test_full_day_hour_range_0_to_24_is_accepted(self):
        entry = self._create_waitlist_entry(
            code="W24",
            from_hour=0,
            to_hour=24,
        )

        stored = WaitlistEntry.objects.get(pk=entry.pk)

        self.assertEqual(stored.from_hour, 0)
        self.assertEqual(stored.to_hour, 24)

    def test_equal_start_and_end_hours_are_rejected(self):
        for index, hour in enumerate((0, 9, 23)):
            with self.subTest(hour=hour):
                code = f"WEQ{index}"
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        self._create_waitlist_entry(
                            code=code,
                            from_hour=hour,
                            to_hour=hour,
                        )

                self.assertFalse(WaitlistEntry.objects.filter(code=code).exists())

    def test_start_hour_later_than_end_hour_is_rejected(self):
        for index, (from_hour, to_hour) in enumerate(((16, 15), (24, 0))):
            with self.subTest(from_hour=from_hour, to_hour=to_hour):
                code = f"WLATE{index}"
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        self._create_waitlist_entry(
                            code=code,
                            from_hour=from_hour,
                            to_hour=to_hour,
                        )

                self.assertFalse(WaitlistEntry.objects.filter(code=code).exists())

    def test_negative_start_hour_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._create_waitlist_entry(
                    code="WNEG",
                    from_hour=-1,
                    to_hour=17,
                )

        self.assertFalse(WaitlistEntry.objects.filter(code="WNEG").exists())

    def test_end_hour_greater_than_24_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._create_waitlist_entry(
                    code="WHIGH",
                    from_hour=23,
                    to_hour=25,
                )

        self.assertFalse(WaitlistEntry.objects.filter(code="WHIGH").exists())

    def test_zero_and_negative_durations_are_rejected(self):
        for index, minutes in enumerate((0, -5, -60)):
            with self.subTest(minutes=minutes):
                code = f"WDUR{index}"
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        self._create_waitlist_entry(code=code, minutes=minutes)

                self.assertFalse(WaitlistEntry.objects.filter(code=code).exists())

    def test_invalid_waitlist_status_is_rejected_by_full_clean(self):
        for invalid_status in ("Archived", "waiting"):
            with self.subTest(status=invalid_status):
                entry = WaitlistEntry(
                    code="WX1",
                    client=self.client_record,
                    preferred_site=self.site,
                    iso_weekday=3,
                    from_hour=15,
                    to_hour=17,
                    minutes=60,
                    status=invalid_status,
                    enquired=date(2027, 4, 14),
                )

                with self.assertRaises(ValidationError) as raised:
                    entry.full_clean()

                self.assertIn("status", raised.exception.message_dict)
                self.assertFalse(WaitlistEntry.objects.filter(code="WX1").exists())

    def test_duplicate_waitlist_codes_are_rejected(self):
        self._create_waitlist_entry(code="W31")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._create_waitlist_entry(
                    code="W31",
                    iso_weekday=4,
                    from_hour=9,
                    to_hour=12,
                )

        self.assertEqual(WaitlistEntry.objects.filter(code="W31").count(), 1)
        self.assertEqual(WaitlistEntry.objects.get(code="W31").iso_weekday, 3)

    def test_site_referenced_by_waitlist_entry_cannot_be_deleted(self):
        entry = self._create_waitlist_entry()

        with self.assertRaises(ProtectedError) as raised:
            self.site.delete()

        self.assertIn(entry, raised.exception.protected_objects)
        self.assertTrue(
            all(
                isinstance(obj, WaitlistEntry)
                for obj in raised.exception.protected_objects
            )
        )
        self.assertTrue(Site.objects.filter(pk=self.site.pk).exists())
        self.assertTrue(WaitlistEntry.objects.filter(pk=entry.pk).exists())


class SiteAndRoomModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.site = Site.objects.create(code="S1")
        cls.room = Room.objects.create(code="R1", site=cls.site)

    def test_room_can_be_associated_with_site(self):
        stored = Room.objects.select_related("site").get(pk=self.room.pk)

        self.assertEqual(stored.site, self.site)
        self.assertEqual(stored.site_id, self.site.pk)
        self.assertEqual(
            list(self.site.rooms.values_list("code", flat=True)),
            ["R1"],
        )

    def test_duplicate_site_codes_are_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Site.objects.create(code="S1")

        self.assertEqual(Site.objects.filter(code="S1").count(), 1)

    def test_duplicate_room_codes_are_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Room.objects.create(code="R1", site=self.site)

        self.assertEqual(Room.objects.filter(code="R1").count(), 1)
        self.assertEqual(self.site.rooms.count(), 1)

    def test_site_containing_room_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError) as raised:
            self.site.delete()

        self.assertIn(self.room, raised.exception.protected_objects)
        self.assertTrue(
            all(isinstance(obj, Room) for obj in raised.exception.protected_objects)
        )
        self.assertTrue(Site.objects.filter(pk=self.site.pk).exists())
        self.assertTrue(Room.objects.filter(pk=self.room.pk).exists())
