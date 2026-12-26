from datetime import date, datetime, timedelta, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .models import Appointment, Client, Room, Site, Therapist


class AdminPerformanceTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = get_user_model().objects.create_superuser(
            username="admin_perf_superuser",
            email="admin.perf@example.invalid",
            password="test-only-password",
        )

    def setUp(self):
        self.client.force_login(self.superuser)

    @staticmethod
    def _create_therapist(code, username):
        user = get_user_model().objects.create_user(username=username)
        return Therapist.objects.create(code=code, user=user)

    def _measure_changelist(self, url, expected_codes):
        warm_up = self.client.get(url)
        self.assertEqual(
            warm_up.status_code,
            200,
            f"Warm-up GET {url} returned HTTP {warm_up.status_code}",
        )

        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url)

        self.assertEqual(
            response.status_code,
            200,
            f"Measured GET {url} returned HTTP {response.status_code}",
        )
        for code in expected_codes:
            self.assertContains(
                response,
                code,
                msg_prefix=f"Expected record {code!r} to be displayed at {url}",
            )
        return len(captured)

    def _assert_queries_do_not_increase(self, small_count, large_count):
        self.assertLessEqual(
            large_count,
            small_count,
            "SQL query count increased with larger dataset: "
            f"small={small_count}, large={large_count}",
        )


class AppointmentFilterQueryPerformanceTests(AdminPerformanceTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        site = Site.objects.create(code="S1")
        room = Room.objects.create(code="R1", site=site)
        therapist = cls._create_therapist("T1", "appointment_filter_therapist_1")
        client_record = Client.objects.create(
            code="AC1",
            name="Appointment Filter Client",
            dob=date(2018, 5, 14),
        )
        start = datetime(2027, 5, 5, 6, 0, tzinfo=dt_timezone.utc)
        Appointment.objects.create(
            code="AA1",
            client=client_record,
            therapist=therapist,
            room=room,
            start=start,
            end=start + timedelta(hours=1),
        )

    def test_appointment_changelist_queries_do_not_increase_with_filter_choices(self):
        url = reverse("admin:clinic_appointment_changelist")
        small_count = self._measure_changelist(url, ("AA1",))

        for index in range(2, 9):
            self._create_therapist(f"T{index}", f"appointment_filter_therapist_{index}")
            site = Site.objects.create(code=f"S{index}")
            Room.objects.create(code=f"R{index}", site=site)

        large_count = self._measure_changelist(url, ("AA1",))
        self._assert_queries_do_not_increase(small_count, large_count)


class ClientFilterQueryPerformanceTests(AdminPerformanceTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        therapist = cls._create_therapist("T1", "client_filter_therapist_1")
        Client.objects.create(
            code="CC1",
            name="Client Filter Client",
            dob=date(2018, 5, 14),
            assigned_therapist=therapist,
        )

    def test_client_changelist_queries_do_not_increase_with_filter_choices(self):
        url = reverse("admin:clinic_client_changelist")
        small_count = self._measure_changelist(url, ("CC1",))

        for index in range(2, 9):
            self._create_therapist(f"T{index}", f"client_filter_therapist_{index}")

        self.assertEqual(Client.objects.count(), 1)
        large_count = self._measure_changelist(url, ("CC1",))
        self._assert_queries_do_not_increase(small_count, large_count)


class AppointmentRowQueryPerformanceTests(AdminPerformanceTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.records = []
        for index in range(1, 9):
            therapist = cls._create_therapist(
                f"RT{index}",
                f"appointment_row_therapist_{index}",
            )
            site = Site.objects.create(code=f"RS{index}")
            room = Room.objects.create(code=f"RR{index}", site=site)
            client_record = Client.objects.create(
                code=f"RC{index}",
                name=f"Appointment Row Client {index}",
                dob=date(2018, 1, 1),
                assigned_therapist=therapist,
            )
            cls.records.append((therapist, room, client_record))

    def _create_appointment(self, index):
        therapist, room, client_record = self.records[index - 1]
        start = datetime(2027, 5, 5, 6, 0, tzinfo=dt_timezone.utc) + timedelta(
            hours=index
        )
        Appointment.objects.create(
            code=f"RA{index}",
            client=client_record,
            therapist=therapist,
            room=room,
            start=start,
            end=start + timedelta(hours=1),
        )

    def test_appointment_changelist_queries_do_not_increase_with_result_rows(self):
        url = reverse("admin:clinic_appointment_changelist")
        self._create_appointment(1)
        small_count = self._measure_changelist(url, ("RA1",))

        for index in range(2, 9):
            self._create_appointment(index)

        large_count = self._measure_changelist(
            url,
            tuple(f"RA{index}" for index in range(1, 9)),
        )
        self._assert_queries_do_not_increase(small_count, large_count)


class ClientRowQueryPerformanceTests(AdminPerformanceTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.therapists = [
            cls._create_therapist(f"CT{index}", f"client_row_therapist_{index}")
            for index in range(1, 9)
        ]

    def _create_client(self, index):
        return Client.objects.create(
            code=f"CR{index}",
            name=f"Client Row Client {index}",
            dob=date(2018, 1, 1),
            assigned_therapist=self.therapists[index - 1],
        )

    def test_client_changelist_queries_do_not_increase_with_result_rows(self):
        url = reverse("admin:clinic_client_changelist")
        self._create_client(1)
        small_count = self._measure_changelist(url, ("CR1",))

        for index in range(2, 9):
            self._create_client(index)

        large_count = self._measure_changelist(
            url,
            tuple(f"CR{index}" for index in range(1, 9)),
        )
        self._assert_queries_do_not_increase(small_count, large_count)


class AdminFilterCorrectnessTests(AdminPerformanceTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.therapist_one = cls._create_therapist(
            "FT1",
            "filter_correctness_therapist_1",
        )
        cls.therapist_two = cls._create_therapist(
            "FT2",
            "filter_correctness_therapist_2",
        )
        site_one = Site.objects.create(code="FS1")
        site_two = Site.objects.create(code="FS2")
        cls.room_one = Room.objects.create(code="FR1", site=site_one)
        room_two = Room.objects.create(code="FR2", site=site_two)

        client_one = Client.objects.create(
            code="FC1",
            name="Filter Client One",
            dob=date(2018, 1, 1),
            assigned_therapist=cls.therapist_one,
        )
        client_two = Client.objects.create(
            code="FC2",
            name="Filter Client Two",
            dob=date(2018, 2, 2),
            assigned_therapist=cls.therapist_two,
        )
        client_unassigned = Client.objects.create(
            code="FC3",
            name="Filter Client Three",
            dob=date(2018, 3, 3),
        )

        start = datetime(2027, 5, 5, 6, 0, tzinfo=dt_timezone.utc)
        Appointment.objects.create(
            code="FA1",
            client=client_one,
            therapist=cls.therapist_one,
            room=cls.room_one,
            start=start,
            end=start + timedelta(hours=1),
        )
        Appointment.objects.create(
            code="FA2",
            client=client_two,
            therapist=cls.therapist_two,
            room=room_two,
            start=start + timedelta(hours=1),
            end=start + timedelta(hours=2),
        )
        Appointment.objects.create(
            code="FA3",
            client=client_unassigned,
            therapist=cls.therapist_one,
            room=room_two,
            start=start + timedelta(hours=2),
            end=start + timedelta(hours=3),
        )

    def _changelist_result_codes(self, url, params):
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        return [obj.code for obj in response.context["cl"].result_list]

    def test_appointment_therapist_filter_returns_only_matching_appointments(self):
        url = reverse("admin:clinic_appointment_changelist")
        codes = self._changelist_result_codes(
            url,
            {"therapist__id__exact": self.therapist_one.pk},
        )

        self.assertCountEqual(codes, ["FA1", "FA3"])

    def test_appointment_room_filter_returns_only_matching_appointments(self):
        url = reverse("admin:clinic_appointment_changelist")
        codes = self._changelist_result_codes(
            url,
            {"room__id__exact": self.room_one.pk},
        )

        self.assertCountEqual(codes, ["FA1"])

    def test_unassigned_therapist_filter_returns_only_unassigned_clients(self):
        url = reverse("admin:clinic_client_changelist")
        codes = self._changelist_result_codes(
            url,
            {"assigned_therapist__isnull": "True"},
        )

        self.assertCountEqual(codes, ["FC3"])


class AdminAccessTests(TestCase):
    def test_anonymous_users_cannot_access_appointment_or_client_changelists(self):
        login_url = reverse("admin:login")

        for url_name in (
            "admin:clinic_appointment_changelist",
            "admin:clinic_client_changelist",
        ):
            with self.subTest(url_name=url_name):
                url = reverse(url_name)
                response = self.client.get(url)

                self.assertEqual(response.status_code, 302)
                self.assertTrue(
                    response["Location"].startswith(login_url),
                    f"Expected redirect to {login_url}, got {response['Location']}",
                )
                self.assertIn("next=", response["Location"])
