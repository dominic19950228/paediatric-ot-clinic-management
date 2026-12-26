import copy
import json
import tempfile
import time
from datetime import date, datetime, timedelta, timezone as dt_timezone
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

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

ALL_MODELS = (
    Site,
    Room,
    Therapist,
    Client,
    Guardian,
    ClientGuardian,
    Appointment,
    WaitlistEntry,
)

EXPECTED_COUNTS = {
    "Site": 1,
    "Room": 1,
    "Therapist": 1,
    "Client": 2,
    "Guardian": 2,
    "ClientGuardian": 3,
    "Appointment": 1,
    "WaitlistEntry": 1,
}


class SeedDemoTestCase(TestCase):
    @staticmethod
    def make_dataset():
        return {
            "as_of": "2027-05-05T12:00:00+10:00",
            "timezone": "Australia/Sydney",
            "site": "S1",
            "room": "R1",
            "therapist": "OT1",
            "clients": [
                {
                    "id": "C1",
                    "name": "Synthetic Child One",
                    "dob": "2017-02-02",
                    "status": "active",
                    "therapist": "OT1",
                },
                {
                    "id": "C2",
                    "name": "Synthetic Child Two",
                    "dob": "2018-03-03",
                    "status": "waiting",
                    "therapist": None,
                },
            ],
            "guardians": [
                {
                    "id": "G1",
                    "name": "Synthetic Guardian One",
                    "email": "guardian.one@example.invalid",
                },
                {
                    "id": "G2",
                    "name": "Synthetic Guardian Two",
                    "email": "guardian.two@example.invalid",
                },
            ],
            "client_guardians": [
                {"client": "C1", "guardian": "G1", "primary": True},
                {"client": "C1", "guardian": "G2", "primary": False},
                {"client": "C2", "guardian": "G1", "primary": True},
            ],
            "appointments": [
                {
                    "id": "A1",
                    "client": "C1",
                    "therapist": "OT1",
                    "room": "R1",
                    "start": "2027-05-03T09:00:00+10:00",
                    "end": "2027-05-03T10:00:00+10:00",
                    "status": "Confirmed",
                }
            ],
            "waitlist": [
                {
                    "id": "W1",
                    "client": "C2",
                    "iso_weekday": 3,
                    "from_hour": 15,
                    "to_hour": 17,
                    "minutes": 60,
                    "site": "S1",
                    "status": "Waiting",
                    "enquired": "2027-04-14",
                }
            ],
        }

    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp_dir.cleanup)
        self.temp_path = Path(self._temp_dir.name)
        self.dataset = self.make_dataset()
        self.fixture_path = self.write_dataset(self.dataset, "clinic.json")
        self.sensitive_values = (
            "Synthetic Child One",
            "Synthetic Child Two",
            "Synthetic Guardian One",
            "Synthetic Guardian Two",
            "guardian.one@example.invalid",
            "guardian.two@example.invalid",
        )

    def write_dataset(self, dataset, filename="dataset.json"):
        path = self.temp_path / filename
        path.write_text(json.dumps(dataset, indent=2), encoding="utf-8")
        return path

    def run_import(self, path=None, dataset=None):
        if path is None:
            path = self.write_dataset(
                self.dataset if dataset is None else dataset,
                "import.json",
            )
        stdout = StringIO()
        with override_settings(DEBUG=True):
            call_command("seed_demo", path=str(path), stdout=stdout)
        return stdout.getvalue()

    def run_import_expecting_error(self, path=None, dataset=None, debug=True):
        if path is None:
            path = self.write_dataset(
                self.dataset if dataset is None else dataset,
                "invalid.json",
            )
        stdout = StringIO()
        with self.assertRaises(CommandError) as context:
            with override_settings(DEBUG=debug):
                call_command("seed_demo", path=str(path), stdout=stdout)
        return str(context.exception)

    def model_counts(self):
        return {model.__name__: model.objects.count() for model in ALL_MODELS}

    def assert_no_records(self):
        for model_name, count in self.model_counts().items():
            self.assertEqual(count, 0, f"{model_name} contains unexpected rows")

    def snapshot_all(self):
        snapshot = {}
        for model in ALL_MODELS:
            fields = [field.attname for field in model._meta.concrete_fields]
            snapshot[model.__name__] = [
                tuple(getattr(obj, name) for name in fields)
                for obj in model.objects.order_by("pk")
            ]
        return snapshot

    def assert_rejected(self, dataset, *fragments):
        error = self.run_import_expecting_error(dataset=dataset)
        for fragment in fragments:
            self.assertIn(fragment, error)
        self.assert_no_records()
        return error


class SuccessfulImportTests(SeedDemoTestCase):
    def test_valid_dataset_imports_successfully(self):
        output = self.run_import()

        self.assertIn("Site: created=1, skipped=0", output)
        self.assertIn("WaitlistEntry: created=1, skipped=0", output)
        self.assertTrue(Site.objects.filter(code="S1").exists())
        self.assertTrue(Room.objects.filter(code="R1").exists())
        self.assertTrue(Therapist.objects.filter(code="OT1").exists())
        self.assertTrue(Client.objects.filter(code="C1").exists())
        self.assertTrue(Client.objects.filter(code="C2").exists())
        self.assertTrue(Guardian.objects.filter(code="G1").exists())
        self.assertTrue(Guardian.objects.filter(code="G2").exists())
        self.assertTrue(ClientGuardian.objects.exists())
        self.assertTrue(Appointment.objects.filter(code="A1").exists())
        self.assertTrue(WaitlistEntry.objects.filter(code="W1").exists())

    def test_exact_record_counts_after_import(self):
        self.run_import()

        self.assertEqual(self.model_counts(), EXPECTED_COUNTS)

    def test_foreign_key_relationships_are_persisted(self):
        self.run_import()

        room = Room.objects.select_related("site").get(code="R1")
        self.assertEqual(room.site.code, "S1")

        therapist = Therapist.objects.get(code="OT1")
        self.assertEqual(therapist.clients.count(), 1)

        client = Client.objects.select_related("assigned_therapist").get(code="C1")
        self.assertEqual(client.assigned_therapist, therapist)

        appointment = Appointment.objects.select_related(
            "client", "therapist", "room__site"
        ).get(code="A1")
        self.assertEqual(appointment.client.code, "C1")
        self.assertEqual(appointment.therapist, therapist)
        self.assertEqual(appointment.room, room)
        self.assertEqual(appointment.room.site.code, "S1")

        entry = WaitlistEntry.objects.select_related(
            "client", "preferred_site"
        ).get(code="W1")
        self.assertEqual(entry.client.code, "C2")
        self.assertEqual(entry.preferred_site.code, "S1")

    def test_shared_guardian_is_linked_to_both_clients(self):
        self.run_import()

        guardian = Guardian.objects.get(code="G1")
        self.assertCountEqual(
            guardian.clients.values_list("code", flat=True),
            ["C1", "C2"],
        )
        self.assertEqual(ClientGuardian.objects.filter(guardian=guardian).count(), 2)

    def test_primary_guardian_flags_are_persisted(self):
        self.run_import()

        links = {
            (link.client.code, link.guardian.code): link.is_primary
            for link in ClientGuardian.objects.select_related("client", "guardian")
        }
        self.assertEqual(
            links,
            {
                ("C1", "G1"): True,
                ("C1", "G2"): False,
                ("C2", "G1"): True,
            },
        )

    def test_client_without_assigned_therapist_stays_unassigned(self):
        self.run_import()

        client = Client.objects.get(code="C2")
        self.assertIsNone(client.assigned_therapist)
        self.assertIsNone(client.assigned_therapist_id)
        self.assertEqual(
            Client.objects.get(code="C1").assigned_therapist.code,
            "OT1",
        )

    def test_appointment_datetime_conversion(self):
        self.run_import()

        appointment = Appointment.objects.get(code="A1")
        expected_start = datetime(2027, 5, 2, 23, 0, tzinfo=dt_timezone.utc)
        expected_end = datetime(2027, 5, 3, 0, 0, tzinfo=dt_timezone.utc)

        self.assertIsNotNone(appointment.start.tzinfo)
        self.assertIsNotNone(appointment.end.tzinfo)
        self.assertEqual(appointment.start, expected_start)
        self.assertEqual(appointment.end, expected_end)
        self.assertEqual(appointment.end - appointment.start, timedelta(hours=1))

    def test_waitlist_preferences_and_status(self):
        self.run_import()

        entry = WaitlistEntry.objects.select_related(
            "client", "preferred_site"
        ).get(code="W1")
        self.assertEqual(entry.client.code, "C2")
        self.assertEqual(entry.preferred_site.code, "S1")
        self.assertEqual(entry.iso_weekday, 3)
        self.assertEqual(entry.from_hour, 15)
        self.assertEqual(entry.to_hour, 17)
        self.assertEqual(entry.minutes, 60)
        self.assertEqual(entry.status, WaitlistEntry.Status.WAITING)
        self.assertEqual(entry.status, "Waiting")
        self.assertEqual(entry.enquired, date(2027, 4, 14))


class IdempotencyTests(SeedDemoTestCase):
    def test_importing_identical_data_twice_creates_no_duplicates(self):
        path = self.write_dataset(self.dataset, "idempotent.json")
        self.run_import(path=path)
        first_counts = self.model_counts()

        self.run_import(path=path)

        self.assertEqual(self.model_counts(), first_counts)
        self.assertEqual(self.model_counts(), EXPECTED_COUNTS)

    def test_second_import_preserves_primary_keys_and_updated_at(self):
        path = self.write_dataset(self.dataset, "idempotent.json")
        self.run_import(path=path)
        before = {
            model.__name__: {
                obj.pk: (obj.created_at, obj.updated_at)
                for obj in model.objects.all()
            }
            for model in ALL_MODELS
        }

        time.sleep(0.02)
        self.run_import(path=path)
        after = {
            model.__name__: {
                obj.pk: (obj.created_at, obj.updated_at)
                for obj in model.objects.all()
            }
            for model in ALL_MODELS
        }

        self.assertEqual(after, before)

    def test_second_import_reports_skipped_records(self):
        path = self.write_dataset(self.dataset, "idempotent.json")
        self.run_import(path=path)

        output = self.run_import(path=path)

        for model_name, count in EXPECTED_COUNTS.items():
            with self.subTest(model=model_name):
                self.assertIn(
                    f"{model_name}: created=0, skipped={count}",
                    output,
                )

    def test_failed_import_does_not_overwrite_manually_edited_record(self):
        self.run_import()
        Client.objects.filter(code="C1").update(name="Manual Edited Name")

        error = self.run_import_expecting_error()

        self.assertIn("clients", error)
        self.assertIn("C1", error)
        self.assertIn("name", error)
        self.assertEqual(
            Client.objects.get(code="C1").name,
            "Manual Edited Name",
        )

    def test_conflicting_existing_record_raises_command_error(self):
        existing = Client.objects.create(
            code="C1",
            name="Existing Client",
            dob=date(2019, 1, 1),
            status="active",
        )

        error = self.run_import_expecting_error()

        self.assertIn("clients", error)
        self.assertIn("C1", error)
        self.assertIn("name", error)
        self.assertEqual(Client.objects.count(), 1)
        self.assertEqual(Client.objects.get(pk=existing.pk).name, "Existing Client")
        counts = self.model_counts()
        for model_name in (
            "Site",
            "Room",
            "Therapist",
            "Guardian",
            "ClientGuardian",
            "Appointment",
            "WaitlistEntry",
        ):
            self.assertEqual(counts[model_name], 0)

    def test_equivalent_timezone_timestamps_do_not_conflict(self):
        self.run_import()
        equivalent = copy.deepcopy(self.dataset)
        equivalent["appointments"][0]["start"] = "2027-05-02T23:00:00+00:00"
        equivalent["appointments"][0]["end"] = "2027-05-03T00:00:00+00:00"

        output = self.run_import(dataset=equivalent)

        self.assertIn("Appointment: created=0, skipped=1", output)
        self.assertEqual(Appointment.objects.count(), 1)
        appointment = Appointment.objects.get(code="A1")
        self.assertEqual(
            appointment.start,
            datetime(2027, 5, 2, 23, 0, tzinfo=dt_timezone.utc),
        )
        self.assertEqual(
            appointment.end,
            datetime(2027, 5, 3, 0, 0, tzinfo=dt_timezone.utc),
        )


class InvalidInputTests(SeedDemoTestCase):
    def test_malformed_json_is_rejected(self):
        path = self.temp_path / "malformed.json"
        path.write_text('{"site": "S1", "clients": [', encoding="utf-8")

        error = self.run_import_expecting_error(path=path)

        self.assertIn("Malformed JSON", error)
        self.assert_no_records()

    def test_missing_input_file_is_rejected(self):
        path = self.temp_path / "missing.json"

        error = self.run_import_expecting_error(path=path)

        self.assertIn("not found", error)
        self.assert_no_records()

    def test_missing_required_collection_is_rejected(self):
        for collection in (
            "clients",
            "guardians",
            "client_guardians",
            "appointments",
            "waitlist",
        ):
            with self.subTest(collection=collection):
                data = copy.deepcopy(self.dataset)
                del data[collection]
                self.assert_rejected(
                    data,
                    "missing required collection",
                    collection,
                )

    def test_missing_required_field_is_rejected(self):
        cases = (
            ("clients", "C1", "name", lambda data: data["clients"][0].pop("name")),
            (
                "guardians",
                "G1",
                "email",
                lambda data: data["guardians"][0].pop("email"),
            ),
            (
                "appointments",
                "A1",
                "start",
                lambda data: data["appointments"][0].pop("start"),
            ),
            (
                "waitlist",
                "W1",
                "iso_weekday",
                lambda data: data["waitlist"][0].pop("iso_weekday"),
            ),
        )
        for collection, code, field, mutate in cases:
            with self.subTest(collection=collection, field=field):
                data = copy.deepcopy(self.dataset)
                mutate(data)
                self.assert_rejected(
                    data,
                    collection,
                    code,
                    field,
                    "missing required field",
                )

    def test_duplicate_external_ids_are_rejected(self):
        cases = (
            ("clients", "C1"),
            ("guardians", "G1"),
            ("appointments", "A1"),
            ("waitlist", "W1"),
        )
        for collection, code in cases:
            with self.subTest(collection=collection):
                data = copy.deepcopy(self.dataset)
                data[collection].append(copy.deepcopy(data[collection][0]))
                self.assert_rejected(
                    data,
                    "Duplicate external ID",
                    collection,
                    code,
                )

    def test_duplicate_client_guardian_pairs_are_rejected(self):
        for primary in (True, False):
            with self.subTest(primary=primary):
                data = copy.deepcopy(self.dataset)
                data["client_guardians"].append(
                    {"client": "C1", "guardian": "G1", "primary": primary}
                )
                self.assert_rejected(
                    data,
                    "Duplicate client-guardian pair",
                    "C1",
                    "G1",
                )

    def test_missing_foreign_key_references_are_rejected(self):
        cases = (
            (
                "clients",
                "C1",
                "Therapist",
                "OT404",
                lambda data: data["clients"][0].__setitem__("therapist", "OT404"),
            ),
            (
                "client_guardians",
                "C1/G404",
                "Guardian",
                "G404",
                lambda data: data["client_guardians"][0].__setitem__(
                    "guardian", "G404"
                ),
            ),
            (
                "appointments",
                "A1",
                "Room",
                "R404",
                lambda data: data["appointments"][0].__setitem__("room", "R404"),
            ),
            (
                "waitlist",
                "W1",
                "Site",
                "S404",
                lambda data: data["waitlist"][0].__setitem__("site", "S404"),
            ),
        )
        for collection, identifier, target_label, target_code, mutate in cases:
            with self.subTest(collection=collection):
                data = copy.deepcopy(self.dataset)
                mutate(data)
                self.assert_rejected(
                    data,
                    collection,
                    identifier,
                    "missing",
                    target_label,
                    target_code,
                )

    def test_invalid_status_values_are_rejected(self):
        cases = (
            (
                "clients",
                "C1",
                lambda data: data["clients"][0].__setitem__("status", "archived"),
            ),
            (
                "appointments",
                "A1",
                lambda data: data["appointments"][0].__setitem__(
                    "status", "Pending"
                ),
            ),
            (
                "waitlist",
                "W1",
                lambda data: data["waitlist"][0].__setitem__("status", "Archived"),
            ),
        )
        for collection, code, mutate in cases:
            with self.subTest(collection=collection):
                data = copy.deepcopy(self.dataset)
                mutate(data)
                self.assert_rejected(data, collection, code, "status")

    def test_invalid_dates_are_rejected(self):
        cases = (
            ("clients", "C1", "dob", "not-a-date"),
            ("clients", "C1", "dob", "2027-02-30"),
            ("waitlist", "W1", "enquired", "2027-13-01"),
            ("waitlist", "W1", "enquired", 123),
        )
        for collection, code, field, value in cases:
            with self.subTest(collection=collection, field=field, value=value):
                data = copy.deepcopy(self.dataset)
                data[collection][0][field] = value
                self.assert_rejected(data, collection, code, field)

    def test_timezone_naive_appointment_datetimes_are_rejected(self):
        cases = (
            ("start", "2027-05-03T09:00:00"),
            ("end", "2027-05-03T10:00:00"),
            ("start", "2027-05-03"),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                data = copy.deepcopy(self.dataset)
                data["appointments"][0][field] = value
                self.assert_rejected(
                    data,
                    "appointments",
                    "A1",
                    field,
                    "timezone",
                )

    def test_invalid_appointment_time_ranges_are_rejected(self):
        cases = (
            ("equal", "2027-05-03T09:00:00+10:00"),
            ("earlier", "2027-05-03T08:00:00+10:00"),
        )
        for label, end_value in cases:
            with self.subTest(case=label):
                data = copy.deepcopy(self.dataset)
                data["appointments"][0]["end"] = end_value
                self.assert_rejected(
                    data,
                    "appointments",
                    "A1",
                    "Invalid",
                )

    def test_invalid_waitlist_preferences_are_rejected(self):
        cases = (
            ("iso_weekday_0", lambda data: data["waitlist"][0].update(iso_weekday=0)),
            ("iso_weekday_8", lambda data: data["waitlist"][0].update(iso_weekday=8)),
            (
                "equal_hours",
                lambda data: data["waitlist"][0].update(
                    from_hour=15, to_hour=15
                ),
            ),
            (
                "reversed_hours",
                lambda data: data["waitlist"][0].update(
                    from_hour=18, to_hour=17
                ),
            ),
            (
                "negative_from_hour",
                lambda data: data["waitlist"][0].update(from_hour=-1),
            ),
            (
                "to_hour_over_24",
                lambda data: data["waitlist"][0].update(to_hour=25),
            ),
            (
                "zero_minutes",
                lambda data: data["waitlist"][0].update(minutes=0),
            ),
            (
                "negative_minutes",
                lambda data: data["waitlist"][0].update(minutes=-5),
            ),
        )
        for label, mutate in cases:
            with self.subTest(case=label):
                data = copy.deepcopy(self.dataset)
                mutate(data)
                self.assert_rejected(
                    data,
                    "waitlist",
                    "W1",
                    "Invalid",
                )

    def test_multiple_primary_guardians_are_rejected(self):
        data = copy.deepcopy(self.dataset)
        data["client_guardians"][1]["primary"] = True

        self.assert_rejected(
            data,
            "client_guardians",
            "C1/G2",
            "Invalid",
        )


class RegressionTests(SeedDemoTestCase):
    def test_numeric_client_and_guardian_names_are_rejected(self):
        cases = (
            ("clients", "C1", lambda data: data["clients"][0].update(name=123)),
            ("clients", "C2", lambda data: data["clients"][1].update(name=0)),
            ("guardians", "G1", lambda data: data["guardians"][0].update(name=456)),
            ("guardians", "G2", lambda data: data["guardians"][1].update(name=78.9)),
        )
        for collection, code, mutate in cases:
            with self.subTest(collection=collection, code=code):
                data = copy.deepcopy(self.dataset)
                mutate(data)
                self.assert_rejected(
                    data,
                    collection,
                    code,
                    "name",
                    "non-blank string",
                )

    def test_whitespace_only_names_are_rejected(self):
        cases = (
            ("clients", 0, "C1", "   "),
            ("clients", 1, "C2", "\t\n"),
            ("guardians", 0, "G1", "   "),
            ("guardians", 1, "G2", "\t"),
        )
        for collection, index, code, value in cases:
            with self.subTest(collection=collection, code=code):
                data = copy.deepcopy(self.dataset)
                data[collection][index]["name"] = value
                self.assert_rejected(
                    data,
                    collection,
                    code,
                    "name",
                    "non-blank string",
                )

    def test_whitespace_only_external_codes_are_rejected(self):
        cases = (
            (
                lambda data: data.__setitem__("site", "   "),
                ("dataset", "site", "non-blank string"),
            ),
            (
                lambda data: data.__setitem__("room", "\t"),
                ("dataset", "room", "non-blank string"),
            ),
            (
                lambda data: data.__setitem__("therapist", " \n "),
                ("dataset", "therapist", "non-blank string"),
            ),
            (
                lambda data: data["clients"][0].__setitem__("id", "   "),
                ("clients", "#1", "id", "non-blank string"),
            ),
            (
                lambda data: data["clients"][0].__setitem__("therapist", "  \t "),
                ("clients", "C1", "therapist", "non-blank string"),
            ),
            (
                lambda data: data["guardians"][0].__setitem__("id", " \t "),
                ("guardians", "#1", "id", "non-blank string"),
            ),
            (
                lambda data: data["client_guardians"][0].__setitem__(
                    "guardian", "  \n "
                ),
                ("client_guardians", "#1", "guardian", "non-blank string"),
            ),
            (
                lambda data: data["appointments"][0].__setitem__("id", "\t "),
                ("appointments", "#1", "id", "non-blank string"),
            ),
            (
                lambda data: data["appointments"][0].__setitem__("client", "   "),
                ("appointments", "A1", "client", "non-blank string"),
            ),
            (
                lambda data: data["appointments"][0].__setitem__("room", "   "),
                ("appointments", "A1", "room", "non-blank string"),
            ),
            (
                lambda data: data["waitlist"][0].__setitem__("id", "   "),
                ("waitlist", "#1", "id", "non-blank string"),
            ),
            (
                lambda data: data["waitlist"][0].__setitem__("client", "\t"),
                ("waitlist", "W1", "client", "non-blank string"),
            ),
            (
                lambda data: data["waitlist"][0].__setitem__("site", "   "),
                ("waitlist", "W1", "site", "non-blank string"),
            ),
        )
        for index, (mutate, fragments) in enumerate(cases):
            with self.subTest(case=index):
                data = copy.deepcopy(self.dataset)
                mutate(data)
                self.assert_rejected(data, *fragments)

    def test_invalid_string_field_types_are_rejected(self):
        cases = (
            (
                lambda data: data["clients"][0].__setitem__("status", 123),
                ("clients", "C1", "status", "non-blank string"),
            ),
            (
                lambda data: data["guardians"][0].__setitem__("email", 123),
                ("guardians", "G1", "email", "non-blank string"),
            ),
            (
                lambda data: data["appointments"][0].__setitem__(
                    "status", ["Confirmed"]
                ),
                ("appointments", "A1", "status", "non-blank string"),
            ),
            (
                lambda data: data["appointments"][0].__setitem__("therapist", 123),
                ("appointments", "A1", "therapist", "non-blank string"),
            ),
            (
                lambda data: data["waitlist"][0].__setitem__("status", 0),
                ("waitlist", "W1", "status", "non-blank string"),
            ),
            (
                lambda data: data["waitlist"][0].__setitem__("client", 123),
                ("waitlist", "W1", "client", "non-blank string"),
            ),
            (
                lambda data: data["clients"][0].__setitem__("id", 123),
                ("clients", "id", "non-blank string"),
            ),
        )
        for index, (mutate, fragments) in enumerate(cases):
            with self.subTest(case=index):
                data = copy.deepcopy(self.dataset)
                mutate(data)
                self.assert_rejected(data, *fragments)

    def test_blank_therapist_references_are_rejected_while_null_remains_valid(self):
        for blank in ("", "   ", "\t"):
            with self.subTest(therapist=blank):
                data = copy.deepcopy(self.dataset)
                data["clients"][0]["therapist"] = blank
                self.assert_rejected(
                    data,
                    "clients",
                    "C1",
                    "therapist",
                    "non-blank string",
                )

        data = copy.deepcopy(self.dataset)
        data["clients"][0]["therapist"] = None

        output = self.run_import(dataset=data)

        self.assertIn("Client: created=2, skipped=0", output)
        self.assertEqual(Client.objects.count(), 2)
        self.assertEqual(Client.objects.filter(assigned_therapist__isnull=True).count(), 2)
        self.assertIsNone(Client.objects.get(code="C1").assigned_therapist)
        self.assertIsNone(Client.objects.get(code="C2").assigned_therapist)


class TransactionAndDataProtectionTests(SeedDemoTestCase):
    def test_failure_in_final_waitlist_record_rolls_back_everything(self):
        data = copy.deepcopy(self.dataset)
        data["waitlist"].append(
            {
                "id": "W2",
                "client": "C2",
                "iso_weekday": 4,
                "from_hour": 9,
                "to_hour": 11,
                "minutes": 60,
                "site": "S1",
                "status": "Unknown",
                "enquired": "2027-04-15",
            }
        )

        error = self.run_import_expecting_error(dataset=data)

        self.assertIn("waitlist", error)
        self.assertIn("W2", error)
        self.assertIn("status", error)
        self.assert_no_records()
        self.assertFalse(Site.objects.filter(code="S1").exists())
        self.assertFalse(Room.objects.filter(code="R1").exists())
        self.assertFalse(Therapist.objects.filter(code="OT1").exists())
        self.assertFalse(Client.objects.filter(code__in=["C1", "C2"]).exists())
        self.assertFalse(Guardian.objects.filter(code__in=["G1", "G2"]).exists())
        self.assertFalse(ClientGuardian.objects.exists())
        self.assertFalse(Appointment.objects.filter(code="A1").exists())
        self.assertFalse(WaitlistEntry.objects.filter(code__in=["W1", "W2"]).exists())

    def test_existing_records_remain_unchanged_after_failed_import(self):
        path = self.write_dataset(self.dataset, "existing.json")
        self.run_import(path=path)
        baseline = self.snapshot_all()
        baseline_counts = self.model_counts()

        data = copy.deepcopy(self.dataset)
        data["clients"].append(
            {
                "id": "C3",
                "name": "Synthetic Child Three",
                "dob": "2019-04-04",
                "status": "inactive",
                "therapist": "OT1",
            }
        )
        data["appointments"].append(
            {
                "id": "A2",
                "client": "C3",
                "therapist": "OT1",
                "room": "R1",
                "start": "2027-05-04T09:00:00+10:00",
                "end": "2027-05-04T10:00:00+10:00",
                "status": "Scheduled",
            }
        )
        data["waitlist"].append(
            {
                "id": "W2",
                "client": "C2",
                "iso_weekday": 4,
                "from_hour": 9,
                "to_hour": 11,
                "minutes": 60,
                "site": "S1",
                "status": "Unknown",
                "enquired": "2027-04-15",
            }
        )

        error = self.run_import_expecting_error(dataset=data)

        self.assertIn("waitlist", error)
        self.assertIn("W2", error)
        self.assertEqual(self.snapshot_all(), baseline)
        self.assertEqual(self.model_counts(), baseline_counts)
        self.assertFalse(Client.objects.filter(code="C3").exists())
        self.assertFalse(Appointment.objects.filter(code="A2").exists())

    def test_debug_false_prevents_execution_without_inserting_records(self):
        error = self.run_import_expecting_error(
            path=self.fixture_path,
            debug=False,
        )

        self.assertIn("DEBUG", error)
        self.assertIn("disabled", error)
        self.assert_no_records()

    def test_validation_errors_do_not_expose_names_or_email_addresses(self):
        cases = (
            (
                "clients",
                "C1",
                "name",
                lambda data: data["clients"][0].__setitem__("name", 123),
            ),
            (
                "clients",
                "C1",
                "status",
                lambda data: data["clients"][0].__setitem__("status", "archived"),
            ),
            (
                "guardians",
                "G1",
                "email",
                lambda data: data["guardians"][0].__setitem__(
                    "email", "not-an-email"
                ),
            ),
            (
                "waitlist",
                "W1",
                "status",
                lambda data: data["waitlist"][0].__setitem__("status", "Unknown"),
            ),
        )
        for collection, code, field, mutate in cases:
            with self.subTest(collection=collection, code=code, field=field):
                data = copy.deepcopy(self.dataset)
                mutate(data)

                error = self.run_import_expecting_error(dataset=data)

                self.assertIn(collection, error)
                self.assertIn(code, error)
                self.assertIn(field, error)
                for sensitive_value in (*self.sensitive_values, "example.invalid"):
                    self.assertNotIn(sensitive_value, error)
                self.assert_no_records()
