# Clinic records and the A18 demo

[Project overview](../README.md) · [Models](../backend/clinic/models.py) · [Synthetic dataset](../clinic.json)

## Synthetic Demo Data

The repository includes `clinic.json`, a synthetic dataset, and `generate.py`, the script used to produce it. All names, email addresses and dates are fictional.

| Model | Records |
| --- | --- |
| Site | 1 |
| Room | 1 |
| Therapist | 1 |
| Client | 40 |
| Guardian | 40 |
| ClientGuardian | 41 |
| Appointment | 30 |
| WaitlistEntry | 10 |
| **Total** | **164** |

The dataset uses a fixed demonstration date of **5 May 2027** and the `Australia/Sydney` timezone. Appointment timestamps include explicit timezone offsets and are normalised to timezone-aware values.

### Import guarantees

- **Validation** — it checks the JSON structure, required fields, string and numeric types, dates, timezone-aware appointment datetimes, status values, foreign-key references, duplicate external IDs and duplicate client-guardian pairs. Model validation runs through `full_clean()`.
- **Transaction rollback** — the import runs inside `transaction.atomic()`. If any record fails, all records created during that run are rolled back.
- **Duplicate prevention** — the command looks up records by stable external codes, or by `(client, guardian)` for relationships. Re-importing identical data skips existing records and creates no duplicates.
- **Existing record conflict detection** — existing business fields are compared with the dataset. Matching records are skipped without changing primary keys or timestamps. Conflicting records raise `CommandError` and roll back the import. Existing records are never overwritten or deleted.
- **`DEBUG=False` restriction** — the command refuses to run unless `DJANGO_DEBUG` is true. It does not bypass the setting.
- **Safe errors and summary output** — errors identify the collection, record code and field where available without printing personal details. A successful run reports created and skipped counts for each model.

These counts describe the seed file alone. Running `setup_demo_users` can add OT2. The seed assigns clients to OT1 or leaves them unassigned. Selector tests use a [separate dataset](../backend/clinic/selector_test_base.py) with multiple therapists and sites. Running `generate.py` overwrites `clinic.json` and is unnecessary for setup.

## A18 acceptance scenario

At **12:00 Sydney time on Wednesday 5 May 2027**, the demo week contains 12 completed, 16 confirmed, one cancelled and one no-show appointment. Six are on Wednesday. Four have status Confirmed, but only A16, A17 and A18 start after noon. A15 ends at noon.

The following steps define the **planned** booking workflow. Today the seed supplies the inputs.

1. Cancel A18 while retaining the original appointment. The slot runs from 16:00 to 17:00 at S1 in R1 with OT1.
2. Match Waiting entries by site, weekday, full availability window, duration and conflicts. Sort by enquiry date and code. Expected order is C31, C32, C40. C33 is paused and C34 must finish by 16:00.
3. C31 declines this offer and stays on the list. C32 accepts. Create a linked replacement, mark the entry Booked, assign OT1 and activate C32 atomically.
4. Expect 31 appointments for the week, two cancelled, 16 confirmed, eight Waiting entries and 31 active clients.
5. Two simultaneous attempts to fill the same slot should yield one booking and one HTTP 409. A failed replacement must preserve the original cancellation and leave no partial updates.

## Database Design

```mermaid
erDiagram
    USER |o--o| THERAPIST : optional_auth
    THERAPIST |o--o{ CLIENT : assigned_therapist
    SITE ||--o{ ROOM : contains
    CLIENT ||--o{ CLIENT_GUARDIAN : has_link
    GUARDIAN ||--o{ CLIENT_GUARDIAN : has_link
    CLIENT ||--o{ APPOINTMENT : attends
    THERAPIST ||--o{ APPOINTMENT : delivers
    ROOM ||--o{ APPOINTMENT : hosts
    CLIENT ||--o{ WAITLIST_ENTRY : waitlist_request
    SITE ||--o{ WAITLIST_ENTRY : preferred_site

    USER {
        integer id PK
        string username UK
    }
    THERAPIST {
        bigint id PK
        string code UK
        integer user_id FK, UK
    }
    SITE {
        bigint id PK
        string code UK
    }
    ROOM {
        bigint id PK
        string code UK
        bigint site_id FK
    }
    CLIENT {
        bigint id PK
        string code UK
        bigint assigned_therapist_id FK
    }
    GUARDIAN {
        bigint id PK
        string code UK
    }
    CLIENT_GUARDIAN {
        bigint id PK
        bigint client_id FK
        bigint guardian_id FK
        boolean is_primary
    }
    APPOINTMENT {
        bigint id PK
        string code UK
        bigint client_id FK
        bigint therapist_id FK
        bigint room_id FK
    }
    WAITLIST_ENTRY {
        bigint id PK
        string code UK
        bigint client_id FK
        bigint preferred_site_id FK
    }
```

### Relationships

- Each clinic model has an internal primary key and a unique external `code` where applicable, so the synthetic importer can reference records by stable codes instead of database identifiers.
- `Therapist.user` is an optional `OneToOneField` to Django's standard `auth.User`. Deleting an authentication user sets the therapist link to null and leaves the therapist record in place.
- `Client.assigned_therapist` is optional. A client may be unassigned or assigned to one therapist.
- `Client.guardians` is a `ManyToManyField` through `ClientGuardian`. The explicit through model allows one guardian to be shared by multiple clients and allows a client to have several guardians with at most one primary.
- `Room` belongs to one `Site`. An `Appointment` requires a client, therapist and room. A `WaitlistEntry` requires a client and a preferred site.
- Appointment timestamps are timezone-aware and stored in UTC, while Django renders them in the configured `Australia/Sydney` timezone. Most non-key fields and the shared `created_at`/`updated_at` timestamps are omitted from the diagram for readability.

## Database Integrity

| Integrity rule | Implementation |
| --- | --- |
| Unique external codes | `code` is unique on `Site`, `Room`, `Therapist`, `Client`, `Guardian`, `Appointment` and `WaitlistEntry`. |
| Unique client-guardian relationships | `unique_client_guardian` prevents duplicate `(client, guardian)` pairs. |
| At most one primary guardian per client | `one_primary_guardian_per_client` is a conditional unique constraint on `client` where `is_primary=True`. |
| Appointment end after start | `appointment_end_after_start` enforces `end > start`. |
| Valid waiting list weekdays | `waitlist_iso_weekday_1_7` restricts `iso_weekday` to 1–7. |
| Valid waiting list time ranges | `waitlist_hours_valid` enforces `0 <= from_hour < to_hour <= 24`. |
| Positive waiting list duration | `waitlist_minutes_positive` requires `minutes > 0`. |
| Protected deletion of referenced records | `on_delete=PROTECT` prevents deleting rooms, therapists, clients, sites and other records that are still referenced. |

Model validation checks field choices and constraints when records are created through Django Admin or passed through `full_clean()` in the importer. `ClientGuardian` links are deleted automatically if their client or guardian is deleted and no protected reference prevents that deletion.

Appointment overlap prevention is **not** implemented. It is planned for the appointment business logic milestone.
