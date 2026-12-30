"""Contract tests for Sydney day boundaries in daily appointment responses."""

from datetime import date, datetime, timedelta, timezone

from django.urls import reverse

from .models import Appointment, Client, Room, Site
from .test_auth_api import AuthApiTestBase


class DailyAppointmentBoundaryTests(AuthApiTestBase):
    """Verify daily filtering across midnight and daylight saving."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.site = Site.objects.create(code="S1")
        cls.room = Room.objects.create(code="R1", site=cls.site)
        cls.child = Client.objects.create(
            code="C01",
            name="Synthetic Child",
            dob=date(2015, 1, 1),
            assigned_therapist=cls.therapist_ot1,
        )

    def setUp(self):
        super().setUp()
        self.login_ok(self.client, self.owner.username)

    @staticmethod
    def parse_utc(value):
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(
            timezone.utc
        )

    def create_appointment(self, code, start, end):
        return Appointment.objects.create(
            code=code,
            client=self.child,
            therapist=self.therapist_ot1,
            room=self.room,
            start=self.parse_utc(start),
            end=self.parse_utc(end),
            status=Appointment.Status.CONFIRMED,
        )

    def get_appointments(self, requested_date):
        response = self.client.get(
            reverse("clinic_api:appointment-list"),
            {"date": requested_date},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["date"], requested_date)
        self.assertEqual(payload["timezone"], "Australia/Sydney")
        self.assertIsInstance(payload["results"], list)
        return payload["results"]

    def test_normal_sydney_day_uses_inclusive_start_and_exclusive_end(self):
        self.create_appointment(
            "A01", "2027-05-04T13:45:00Z", "2027-05-04T14:00:00Z"
        )
        self.create_appointment(
            "A02", "2027-05-04T14:00:00Z", "2027-05-04T14:15:00Z"
        )
        self.create_appointment(
            "A03", "2027-05-05T13:45:00Z", "2027-05-05T14:00:00Z"
        )
        self.create_appointment(
            "A04", "2027-05-05T14:00:00Z", "2027-05-05T14:15:00Z"
        )

        results = self.get_appointments("2027-05-05")

        self.assertEqual([item["code"] for item in results], ["A02", "A03"])
        self.assertEqual(
            results[0]["start"], "2027-05-05T00:00:00+10:00"
        )
        self.assertEqual(results[1]["end"], "2027-05-06T00:00:00+10:00")

    def test_microsecond_precision_is_preserved_at_day_boundaries(self):
        self.create_appointment(
            "A01",
            "2027-05-04T13:59:59.999999Z",
            "2027-05-04T14:00:00Z",
        )
        self.create_appointment(
            "A02",
            "2027-05-05T13:59:59.999999Z",
            "2027-05-05T14:00:00Z",
        )
        self.create_appointment(
            "A03", "2027-05-05T14:00:00Z", "2027-05-05T14:15:00Z"
        )

        results = self.get_appointments("2027-05-05")

        self.assertEqual([item["code"] for item in results], ["A02"])
        self.assertEqual(
            results[0]["start"], "2027-05-05T23:59:59.999999+10:00"
        )

    def test_daylight_saving_start_uses_23_hour_day_boundaries(self):
        self.create_appointment(
            "A01", "2027-10-02T13:45:00Z", "2027-10-02T14:00:00Z"
        )
        self.create_appointment(
            "A02", "2027-10-02T14:00:00Z", "2027-10-02T14:15:00Z"
        )
        self.create_appointment(
            "A03", "2027-10-03T12:45:00Z", "2027-10-03T13:00:00Z"
        )
        self.create_appointment(
            "A04", "2027-10-03T13:00:00Z", "2027-10-03T13:15:00Z"
        )
        self.create_appointment(
            "A05", "2027-10-03T13:30:00Z", "2027-10-03T13:45:00Z"
        )

        results = self.get_appointments("2027-10-03")

        self.assertEqual([item["code"] for item in results], ["A02", "A03"])
        self.assertEqual(
            results[0]["start"], "2027-10-03T00:00:00+10:00"
        )
        self.assertEqual(
            results[1]["end"], "2027-10-04T00:00:00+11:00"
        )

    def test_daylight_saving_end_uses_25_hour_day_boundaries(self):
        self.create_appointment(
            "A01", "2027-04-03T12:45:00Z", "2027-04-03T13:00:00Z"
        )
        self.create_appointment(
            "A02", "2027-04-03T13:00:00Z", "2027-04-03T13:15:00Z"
        )
        self.create_appointment(
            "A03", "2027-04-04T13:15:00Z", "2027-04-04T13:30:00Z"
        )
        self.create_appointment(
            "A04", "2027-04-04T13:45:00Z", "2027-04-04T14:00:00Z"
        )
        self.create_appointment(
            "A05", "2027-04-04T14:00:00Z", "2027-04-04T14:15:00Z"
        )

        results = self.get_appointments("2027-04-04")

        self.assertEqual(
            [item["code"] for item in results], ["A02", "A03", "A04"]
        )
        self.assertEqual(
            results[0]["start"], "2027-04-04T00:00:00+11:00"
        )
        self.assertEqual(
            results[2]["end"], "2027-04-05T00:00:00+10:00"
        )

    def test_repeated_sydney_local_hour_orders_distinct_instants(self):
        self.create_appointment(
            "A01", "2027-04-03T16:30:00Z", "2027-04-03T16:45:00Z"
        )
        self.create_appointment(
            "A02", "2027-04-03T15:30:00Z", "2027-04-03T15:45:00Z"
        )

        results = self.get_appointments("2027-04-04")

        self.assertEqual(len(results), 2)
        self.assertEqual([item["code"] for item in results], ["A02", "A01"])
        self.assertEqual(
            results[0]["start"], "2027-04-04T02:30:00+11:00"
        )
        self.assertEqual(
            results[1]["start"], "2027-04-04T02:30:00+10:00"
        )
        first_start = datetime.fromisoformat(results[0]["start"])
        second_start = datetime.fromisoformat(results[1]["start"])
        self.assertEqual(
            second_start - first_start, timedelta(hours=1)
        )

    def test_appointment_spanning_dst_transition_preserves_elapsed_duration(self):
        self.create_appointment(
            "A01", "2027-10-02T15:45:00Z", "2027-10-02T16:15:00Z"
        )

        results = self.get_appointments("2027-10-03")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["code"], "A01")
        self.assertEqual(
            results[0]["start"], "2027-10-03T01:45:00+10:00"
        )
        self.assertEqual(results[0]["end"], "2027-10-03T03:15:00+11:00")
        start = datetime.fromisoformat(results[0]["start"])
        end = datetime.fromisoformat(results[0]["end"])
        self.assertEqual(end - start, timedelta(minutes=30))
