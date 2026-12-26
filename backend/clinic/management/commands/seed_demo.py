"""Management command that imports the synthetic clinic demo dataset."""

import json
from datetime import date, datetime, timezone as dt_timezone
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from clinic.models import (
    Appointment,
    Client,
    ClientGuardian,
    Guardian,
    Room,
    Site,
    Therapist,
    WaitlistEntry,
)


class Command(BaseCommand):
    help = "Import synthetic clinic demo data from a JSON dataset."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            dest="path",
            default=None,
            help="Path to the JSON dataset (default: <project root>/clinic.json).",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo is disabled when Django DEBUG is False.")

        default_path = settings.BASE_DIR.parent / "clinic.json"
        path = Path(options["path"]) if options.get("path") else default_path

        data = self._load_dataset(path)
        self._validate_dataset_structure(data)

        counts = {
            "Site": {"created": 0, "skipped": 0},
            "Room": {"created": 0, "skipped": 0},
            "Therapist": {"created": 0, "skipped": 0},
            "Client": {"created": 0, "skipped": 0},
            "Guardian": {"created": 0, "skipped": 0},
            "ClientGuardian": {"created": 0, "skipped": 0},
            "Appointment": {"created": 0, "skipped": 0},
            "WaitlistEntry": {"created": 0, "skipped": 0},
        }

        with transaction.atomic():
            site = self._import_site(data, counts)
            self._import_room(data, site, counts)
            self._import_therapist(data, counts)
            self._import_clients(data, counts)
            self._import_guardians(data, counts)
            self._import_client_guardians(data, counts)
            self._import_appointments(data, counts)
            self._import_waitlist_entries(data, counts)

        for model_name, tally in counts.items():
            self.stdout.write(
                f"{model_name}: created={tally['created']}, "
                f"skipped={tally['skipped']}"
            )

    def _load_dataset(self, path):
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError as exc:
            raise CommandError(f"Dataset file not found: {path}") from exc
        except json.JSONDecodeError as exc:
            raise CommandError(
                f"Malformed JSON in {path}: {exc.msg} "
                f"(line {exc.lineno}, column {exc.colno})."
            ) from exc
        except UnicodeDecodeError as exc:
            raise CommandError(f"Dataset file is not valid UTF-8: {path}") from exc
        except OSError as exc:
            raise CommandError(
                f"Could not read dataset file {path}: {exc.strerror or exc}"
            ) from exc

        if not isinstance(data, dict):
            raise CommandError("Dataset root must be a JSON object.")
        return data

    def _validate_dataset_structure(self, data):
        for field in ("site", "room", "therapist"):
            self._required_string(data, field, "dataset")

        for collection in (
            "clients",
            "guardians",
            "client_guardians",
            "appointments",
            "waitlist",
        ):
            if collection not in data:
                raise CommandError(
                    f"Dataset is missing required collection {collection!r}."
                )
            if not isinstance(data[collection], list):
                raise CommandError(
                    f"Dataset collection {collection!r} must be a JSON array."
                )

    def _import_site(self, data, counts):
        code = self._required_string(data, "site", "dataset")
        return self._create_or_skip(
            Site,
            "site",
            code,
            {"code": code},
            {},
            counts["Site"],
        )

    def _import_room(self, data, site, counts):
        code = self._required_string(data, "room", "dataset")
        return self._create_or_skip(
            Room,
            "room",
            code,
            {"code": code},
            {"site": site},
            counts["Room"],
        )

    def _import_therapist(self, data, counts):
        code = self._required_string(data, "therapist", "dataset")
        return self._create_or_skip(
            Therapist,
            "therapist",
            code,
            {"code": code},
            {},
            counts["Therapist"],
        )

    def _import_clients(self, data, counts):
        seen_codes = set()
        for index, record in enumerate(data["clients"], start=1):
            self._ensure_mapping(record, "clients", index)
            code = self._required_string(record, "id", "clients", f"#{index}")
            self._check_unique_code(seen_codes, code, "clients")

            name = self._required_string(record, "name", "clients", code)
            dob = self._parse_date(record, "dob", "clients", code)
            status = self._required_string(record, "status", "clients", code)

            therapist_code = record.get("therapist")
            if therapist_code is None:
                assigned_therapist = None
            else:
                if not isinstance(therapist_code, str) or not therapist_code.strip():
                    raise CommandError(
                        f"Invalid clients record {code!r}: field 'therapist' "
                        "must be a non-blank string or null."
                    )
                assigned_therapist = self._resolve(
                    Therapist,
                    therapist_code,
                    "clients",
                    code,
                    "Therapist",
                )

            self._create_or_skip(
                Client,
                "clients",
                code,
                {"code": code},
                {
                    "name": name,
                    "dob": dob,
                    "status": status,
                    "assigned_therapist": assigned_therapist,
                },
                counts["Client"],
            )

    def _import_guardians(self, data, counts):
        seen_codes = set()
        for index, record in enumerate(data["guardians"], start=1):
            self._ensure_mapping(record, "guardians", index)
            code = self._required_string(record, "id", "guardians", f"#{index}")
            self._check_unique_code(seen_codes, code, "guardians")

            name = self._required_string(record, "name", "guardians", code)
            email = self._required_string(record, "email", "guardians", code)

            self._create_or_skip(
                Guardian,
                "guardians",
                code,
                {"code": code},
                {"name": name, "email": email},
                counts["Guardian"],
            )

    def _import_client_guardians(self, data, counts):
        seen_pairs = set()
        for index, record in enumerate(data["client_guardians"], start=1):
            self._ensure_mapping(record, "client_guardians", index)
            client_code = self._required_string(
                record, "client", "client_guardians", f"#{index}"
            )
            guardian_code = self._required_string(
                record, "guardian", "client_guardians", f"#{index}"
            )
            identifier = f"{client_code}/{guardian_code}"

            pair = (client_code, guardian_code)
            if pair in seen_pairs:
                raise CommandError(
                    "Duplicate client-guardian pair for client "
                    f"{client_code!r} and guardian {guardian_code!r} "
                    "in client_guardians."
                )
            seen_pairs.add(pair)

            is_primary = self._required_bool(
                record, "primary", "client_guardians", identifier
            )
            client = self._resolve(
                Client, client_code, "client_guardians", identifier, "Client"
            )
            guardian = self._resolve(
                Guardian, guardian_code, "client_guardians", identifier, "Guardian"
            )

            self._create_or_skip(
                ClientGuardian,
                "client_guardians",
                identifier,
                {"client": client, "guardian": guardian},
                {"is_primary": is_primary},
                counts["ClientGuardian"],
            )

    def _import_appointments(self, data, counts):
        seen_codes = set()
        for index, record in enumerate(data["appointments"], start=1):
            self._ensure_mapping(record, "appointments", index)
            code = self._required_string(record, "id", "appointments", f"#{index}")
            self._check_unique_code(seen_codes, code, "appointments")

            client_code = self._required_string(
                record, "client", "appointments", code
            )
            therapist_code = self._required_string(
                record, "therapist", "appointments", code
            )
            room_code = self._required_string(record, "room", "appointments", code)
            start = self._parse_datetime(record, "start", "appointments", code)
            end = self._parse_datetime(record, "end", "appointments", code)
            status = self._required_string(record, "status", "appointments", code)

            client = self._resolve(
                Client, client_code, "appointments", code, "Client"
            )
            therapist = self._resolve(
                Therapist, therapist_code, "appointments", code, "Therapist"
            )
            room = self._resolve(Room, room_code, "appointments", code, "Room")

            self._create_or_skip(
                Appointment,
                "appointments",
                code,
                {"code": code},
                {
                    "client": client,
                    "therapist": therapist,
                    "room": room,
                    "start": start,
                    "end": end,
                    "status": status,
                },
                counts["Appointment"],
            )

    def _import_waitlist_entries(self, data, counts):
        seen_codes = set()
        for index, record in enumerate(data["waitlist"], start=1):
            self._ensure_mapping(record, "waitlist", index)
            code = self._required_string(record, "id", "waitlist", f"#{index}")
            self._check_unique_code(seen_codes, code, "waitlist")

            client_code = self._required_string(record, "client", "waitlist", code)
            site_code = self._required_string(record, "site", "waitlist", code)
            iso_weekday = self._required_int(
                record, "iso_weekday", "waitlist", code
            )
            from_hour = self._required_int(record, "from_hour", "waitlist", code)
            to_hour = self._required_int(record, "to_hour", "waitlist", code)
            minutes = self._required_int(record, "minutes", "waitlist", code)
            status = self._required_string(record, "status", "waitlist", code)
            enquired = self._parse_date(record, "enquired", "waitlist", code)

            client = self._resolve(Client, client_code, "waitlist", code, "Client")
            preferred_site = self._resolve(
                Site, site_code, "waitlist", code, "Site"
            )

            self._create_or_skip(
                WaitlistEntry,
                "waitlist",
                code,
                {"code": code},
                {
                    "client": client,
                    "preferred_site": preferred_site,
                    "iso_weekday": iso_weekday,
                    "from_hour": from_hour,
                    "to_hour": to_hour,
                    "minutes": minutes,
                    "status": status,
                    "enquired": enquired,
                },
                counts["WaitlistEntry"],
            )

    def _create_or_skip(self, model, collection, identifier, lookup, defaults, counts):
        candidate = model(**lookup, **defaults)
        existing = model._default_manager.filter(**lookup).first()
        if existing is not None:
            mismatched = []
            for field_name in defaults:
                field = model._meta.get_field(field_name)
                if getattr(existing, field.attname) != getattr(candidate, field.attname):
                    mismatched.append(field_name)
            if mismatched:
                raise CommandError(
                    f"Conflicting {collection} record {identifier!r}: existing "
                    f"data differs in field(s) {', '.join(mismatched)}."
                )
            counts["skipped"] += 1
            return existing

        try:
            candidate.full_clean()
            candidate.save()
        except ValidationError as exc:
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: "
                f"{self._format_validation_error(exc)}."
            ) from exc
        except IntegrityError as exc:
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: "
                "violates a database constraint."
            ) from exc
        counts["created"] += 1
        return candidate

    def _resolve(self, model, code, collection, identifier, target_label):
        if not isinstance(code, str) or not code.strip():
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: referenced "
                f"{target_label} code must be a non-blank string."
            )
        obj = model._default_manager.filter(code=code).first()
        if obj is None:
            raise CommandError(
                f"{collection} record {identifier!r} references missing "
                f"{target_label} {code!r}."
            )
        return obj

    def _required_field(self, record, field, collection, identifier=None):
        if field not in record or record[field] is None:
            if identifier is None:
                raise CommandError(
                    f"{collection} is missing required field {field!r}."
                )
            raise CommandError(
                f"{collection} record {identifier!r} is missing required "
                f"field {field!r}."
            )
        return record[field]

    def _required_string(self, record, field, collection, identifier=None):
        value = self._required_field(record, field, collection, identifier)
        if not isinstance(value, str) or not value.strip():
            if identifier is None:
                raise CommandError(
                    f"Invalid {collection}: field {field!r} must be a "
                    "non-blank string."
                )
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} must be a non-blank string."
            )
        return value

    def _required_int(self, record, field, collection, identifier):
        value = self._required_field(record, field, collection, identifier)
        if isinstance(value, bool) or not isinstance(value, int):
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} must be an integer."
            )
        return value

    def _required_bool(self, record, field, collection, identifier):
        value = self._required_field(record, field, collection, identifier)
        if not isinstance(value, bool):
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} must be a boolean."
            )
        return value

    def _parse_date(self, record, field, collection, identifier):
        value = self._required_field(record, field, collection, identifier)
        if not isinstance(value, str):
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} must be an ISO 8601 date string."
            )
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} is not a valid ISO 8601 date."
            ) from exc

    def _parse_datetime(self, record, field, collection, identifier):
        value = self._required_field(record, field, collection, identifier)
        if not isinstance(value, str):
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} must be an ISO 8601 datetime string."
            )
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError as exc:
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} is not a valid ISO 8601 datetime."
            ) from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise CommandError(
                f"Invalid {collection} record {identifier!r}: field "
                f"{field!r} must include timezone information."
            )
        return parsed.astimezone(dt_timezone.utc)

    def _ensure_mapping(self, record, collection, index):
        if not isinstance(record, dict):
            raise CommandError(
                f"{collection}[{index}] must be a JSON object."
            )

    def _check_unique_code(self, seen_codes, code, collection):
        if code in seen_codes:
            raise CommandError(
                f"Duplicate external ID {code!r} in {collection}."
            )
        seen_codes.add(code)

    def _format_validation_error(self, error):
        if hasattr(error, "error_dict"):
            parts = []
            for field, field_errors in error.error_dict.items():
                codes = sorted(
                    {field_error.code or "invalid" for field_error in field_errors}
                )
                parts.append(f"{field} ({', '.join(codes)})")
            if parts:
                return "; ".join(parts)
            return "validation failed"

        codes = sorted(
            {field_error.code or "invalid" for field_error in error.error_list}
        )
        if codes:
            return ", ".join(codes)
        return "validation failed"
