"""Contract tests for successful daily appointment API responses."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.urls import reverse

from .models import Appointment, Client, Room, Site
from .test_auth_api import AuthApiTestBase

SYDNEY = ZoneInfo("Australia/Sydney")


class DailyAppointmentResponseTests(AuthApiTestBase):
    """Verify the successful daily appointment response contract."""

    def create_site(self, code="S1"):
        return Site.objects.create(code=code)

    def create_room(self, code, site):
        return Room.objects.create(code=code, site=site)

    def create_client(self, code, name, assigned_therapist):
        return Client.objects.create(
            code=code,
            name=name,
            dob=date(2015, 1, 1),
            assigned_therapist=assigned_therapist,
        )

    def create_appointment(
        self,
        code,
        client,
        therapist,
        room,
        start,
        end,
        status=Appointment.Status.SCHEDULED,
    ):
        return Appointment.objects.create(
            code=code,
            client=client,
            therapist=therapist,
            room=room,
            start=start,
            end=end,
            status=status,
        )

    def request_appointments(self, date_value):
        return self.client.get(
            reverse("clinic_api:appointment-list"),
            {"date": date_value},
            HTTP_ACCEPT="application/json",
        )

    def test_response_structure_matches_contract(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        client = self.create_client(
            "C16", "Demo Child 16", self.therapist_ot1
        )
        self.create_appointment(
            "A16",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 5, 13, 0, tzinfo=SYDNEY),
            datetime(2027, 5, 5, 14, 0, tzinfo=SYDNEY),
            Appointment.Status.CONFIRMED,
        )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        payload = response.json()
        self.assertIsInstance(payload, dict)
        self.assertEqual(set(payload), {"date", "timezone", "results"})
        self.assertEqual(payload["date"], "2027-05-05")
        self.assertEqual(payload["timezone"], "Australia/Sydney")
        self.assertIsInstance(payload["results"], list)
        self.assertEqual(len(payload["results"]), 1)
        self.assertEqual(
            payload,
            {
                "date": "2027-05-05",
                "timezone": "Australia/Sydney",
                "results": [
                    {
                        "code": "A16",
                        "start": "2027-05-05T13:00:00+10:00",
                        "end": "2027-05-05T14:00:00+10:00",
                        "status": "Confirmed",
                        "client": {
                            "code": "C16",
                            "name": "Demo Child 16",
                        },
                        "therapist_code": "OT1",
                        "room_code": "R1",
                    }
                ],
            },
        )

    def test_appointment_field_whitelist_excludes_extra_data(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        client = self.create_client(
            "C01", "Synthetic Child", self.therapist_ot1
        )
        self.create_appointment(
            "A01",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 5, 9, 0, tzinfo=SYDNEY),
            datetime(2027, 5, 5, 10, 0, tzinfo=SYDNEY),
            Appointment.Status.SCHEDULED,
        )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["results"]), 1)
        appointment = payload["results"][0]
        self.assertEqual(
            set(appointment),
            {
                "code",
                "start",
                "end",
                "status",
                "client",
                "therapist_code",
                "room_code",
            },
        )
        self.assertEqual(set(appointment["client"]), {"code", "name"})
        self.assertEqual(
            appointment,
            {
                "code": "A01",
                "start": "2027-05-05T09:00:00+10:00",
                "end": "2027-05-05T10:00:00+10:00",
                "status": "Scheduled",
                "client": {"code": "C01", "name": "Synthetic Child"},
                "therapist_code": "OT1",
                "room_code": "R1",
            },
        )

    def test_empty_daily_schedule_returns_empty_results(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        client = self.create_client(
            "C01", "Synthetic Child", self.therapist_ot1
        )
        self.create_appointment(
            "A01",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 6, 9, 0, tzinfo=SYDNEY),
            datetime(2027, 5, 6, 10, 0, tzinfo=SYDNEY),
        )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "date": "2027-05-05",
                "timezone": "Australia/Sydney",
                "results": [],
            },
        )

    def test_all_appointment_statuses_are_returned_chronologically(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        client = self.create_client(
            "C01", "Synthetic Child", self.therapist_ot1
        )
        statuses = (
            Appointment.Status.SCHEDULED,
            Appointment.Status.CONFIRMED,
            Appointment.Status.COMPLETED,
            Appointment.Status.CANCELLED,
            Appointment.Status.NO_SHOW,
        )
        for index, status in enumerate(statuses):
            hour = 9 + index
            self.create_appointment(
                f"A{index + 1:02d}",
                client,
                self.therapist_ot1,
                room,
                datetime(2027, 5, 5, hour, 0, tzinfo=SYDNEY),
                datetime(2027, 5, 5, hour + 1, 0, tzinfo=SYDNEY),
                status,
            )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 5)
        self.assertEqual(
            [item["status"] for item in results],
            ["Scheduled", "Confirmed", "Completed", "Cancelled", "NoShow"],
        )

    def test_appointments_are_ordered_by_start_time(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        client = self.create_client(
            "C01", "Synthetic Child", self.therapist_ot1
        )
        self.create_appointment(
            "A01",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 5, 15, 0, tzinfo=SYDNEY),
            datetime(2027, 5, 5, 16, 0, tzinfo=SYDNEY),
        )
        self.create_appointment(
            "A03",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 5, 9, 0, tzinfo=SYDNEY),
            datetime(2027, 5, 5, 10, 0, tzinfo=SYDNEY),
        )
        self.create_appointment(
            "A02",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 5, 13, 0, tzinfo=SYDNEY),
            datetime(2027, 5, 5, 14, 0, tzinfo=SYDNEY),
        )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["code"] for item in response.json()["results"]],
            ["A03", "A02", "A01"],
        )

    def test_equal_start_times_are_ordered_by_appointment_code(self):
        site = self.create_site()
        room_one = self.create_room("R1", site)
        room_two = self.create_room("R2", site)
        client_one = self.create_client(
            "C01", "Synthetic Child One", self.therapist_ot1
        )
        client_two = self.create_client(
            "C02", "Synthetic Child Two", self.therapist_ot2
        )
        start = datetime(2027, 5, 5, 9, 0, tzinfo=SYDNEY)
        end = datetime(2027, 5, 5, 10, 0, tzinfo=SYDNEY)
        self.create_appointment(
            "A02",
            client_one,
            self.therapist_ot1,
            room_one,
            start,
            end,
        )
        self.create_appointment(
            "A01",
            client_two,
            self.therapist_ot2,
            room_two,
            start,
            end,
        )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["code"] for item in response.json()["results"]],
            ["A01", "A02"],
        )

    def test_cross_midnight_appointments_belong_to_sydney_start_date(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        client = self.create_client(
            "C01", "Synthetic Child", self.therapist_ot1
        )
        self.create_appointment(
            "A01",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 4, 23, 30, tzinfo=SYDNEY),
            datetime(2027, 5, 5, 0, 30, tzinfo=SYDNEY),
        )
        self.create_appointment(
            "A02",
            client,
            self.therapist_ot1,
            room,
            datetime(2027, 5, 5, 23, 30, tzinfo=SYDNEY),
            datetime(2027, 5, 6, 0, 30, tzinfo=SYDNEY),
        )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual([item["code"] for item in results], ["A02"])
        self.assertEqual(
            results[0]["start"], "2027-05-05T23:30:00+10:00"
        )
        self.assertEqual(
            results[0]["end"], "2027-05-06T00:30:00+10:00"
        )

    def test_day_with_more_than_default_page_size_is_not_paginated(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        client = self.create_client(
            "C01", "Synthetic Child", self.therapist_ot1
        )
        first_start = datetime(2027, 5, 5, 8, 0, tzinfo=SYDNEY)
        expected_codes = [f"A{index:02d}" for index in range(1, 31)]
        for index, code in enumerate(expected_codes):
            start = first_start + timedelta(minutes=15 * index)
            self.create_appointment(
                code,
                client,
                self.therapist_ot1,
                room,
                start,
                start + timedelta(minutes=15),
            )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(set(payload), {"date", "timezone", "results"})
        self.assertEqual(len(payload["results"]), 30)
        self.assertEqual(
            [item["code"] for item in payload["results"]],
            expected_codes,
        )
        for field in ("count", "next", "previous"):
            self.assertNotIn(field, payload)

    def test_demo_day_acceptance_scenario(self):
        site = self.create_site()
        room = self.create_room("R1", site)
        schedule = (
            ("A13", 13, 9, 10, Appointment.Status.COMPLETED),
            ("A14", 14, 10, 11, Appointment.Status.COMPLETED),
            ("A15", 15, 11, 12, Appointment.Status.CONFIRMED),
            ("A16", 16, 13, 14, Appointment.Status.CONFIRMED),
            ("A17", 17, 15, 16, Appointment.Status.CONFIRMED),
            ("A18", 18, 16, 17, Appointment.Status.CONFIRMED),
        )
        for code, client_number, start_hour, end_hour, status in schedule:
            client = self.create_client(
                f"C{client_number}",
                f"Demo Child {client_number}",
                self.therapist_ot1,
            )
            self.create_appointment(
                code,
                client,
                self.therapist_ot1,
                room,
                datetime(2027, 5, 5, start_hour, 0, tzinfo=SYDNEY),
                datetime(2027, 5, 5, end_hour, 0, tzinfo=SYDNEY),
                status,
            )
        self.login_ok(self.client, self.owner.username)

        response = self.request_appointments("2027-05-05")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        results = payload["results"]
        self.assertEqual(
            set(payload), {"date", "timezone", "results"}
        )
        self.assertEqual(len(results), 6)
        self.assertEqual(
            [item["code"] for item in results],
            ["A13", "A14", "A15", "A16", "A17", "A18"],
        )
        self.assertEqual(
            sum(item["status"] == "Confirmed" for item in results), 4
        )
        self.assertEqual(
            sum(item["status"] == "Completed" for item in results), 2
        )
        reference_instant = datetime.fromisoformat(
            "2027-05-05T12:00:00+10:00"
        )
        upcoming = [
            item
            for item in results
            if item["status"] == "Confirmed"
            and datetime.fromisoformat(item["start"]) > reference_instant
        ]
        self.assertEqual(
            [item["code"] for item in upcoming],
            ["A16", "A17", "A18"],
        )
        self.assertEqual(upcoming[0]["code"], "A16")
