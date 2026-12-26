# Paediatric OT Clinic Management System

## Overview

The Paediatric OT Clinic Management System is a personal development project for a small paediatric occupational therapy practice. It provides a Django Admin interface backed by PostgreSQL to record and manage core clinic reference data: sites, rooms, therapists, clients, guardians, appointments and waiting-list entries.

The current implementation focuses on reliable data storage, administrative workflows and data integrity. Clinic staff can use Django Admin to search, filter and maintain records, while a management command imports a synthetic demonstration dataset. All data in this repository is fictional and is intended for development and portfolio use only.

## Project Status

- **Milestone 1 — Database and Django Admin:** completed.
- **Milestone 2 — Authentication and Authorisation:** in progress.

Milestone 1 provides the clinic data model, Django Admin configuration, database constraints, query optimisation and a tested synthetic data importer. Appointment booking rules, waiting-list automation, a REST API, a React frontend and reporting are planned for later milestones.

## Implemented Features

- Client management
- Guardian management
- Multiple guardians per client
- Shared guardians across multiple clients
- Primary guardian designation
- Therapist management
- Appointment data management
- Waiting list data management
- Site and room management
- Django Admin search and filtering
- Database integrity constraints
- Transactional synthetic data import
- Idempotent data import
- Admin query optimisation
- Automated database and regression testing

These features are currently available through Django Admin and the `seed_demo` management command. They provide data storage, validation and administration, not a complete clinical workflow. Scheduling rules, waiting-list automation and patient-facing features are not yet implemented.

## Technology Stack

| Status | Technologies |
| --- | --- |
| Implemented | Python 3.12, Django 5.2.20, PostgreSQL 16, psycopg[binary] 3.3.11, Docker, Docker Compose, Django Authentication, Django TestCase |
| Planned | Django REST Framework, React, TypeScript, Tailwind CSS, GitHub Actions |

Python is run inside the `web` container. The setup instructions use Git, Docker Desktop with Docker Compose and PowerShell.

## System Architecture

The current system is a server-rendered Django application. There is no REST API or React frontend in the implemented architecture.

```mermaid
flowchart LR
    Browser["Browser<br/>Django Admin UI"]
    subgraph Web["web container"]
        Admin["Django Admin"]
        Auth["Django Authentication"]
        ORM["Django ORM<br/>clinic models"]
        Seed["seed_demo<br/>management command"]
    end
    DB[("PostgreSQL 16<br/>db container")]
    JSON["Synthetic JSON dataset<br/>clinic.json"]

    Browser -->|"HTTP on localhost:8000"| Admin
    Admin --> Auth
    Admin --> ORM
    Auth --> ORM
    ORM -->|"SQL via psycopg"| DB
    JSON --> Seed
    Seed --> ORM
```

Django Admin and Django Authentication run in the `web` container. Database access goes through the Django ORM and psycopg to PostgreSQL in the `db` container. The `seed_demo` command reads the synthetic JSON dataset and imports records through the same models.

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
- `Client.guardians` is a `ManyToManyField` through `ClientGuardian`. The explicit through model allows one guardian to be shared by multiple clients and allows a client to have multiple guardians with one marked primary.
- `Room` belongs to one `Site`; an `Appointment` requires a client, therapist and room; a `WaitlistEntry` requires a client and a preferred site.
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

## Performance Optimisation

We found an N+1 query problem in the Django Admin sidebar. Rendering filter labels triggered a separate query for each related object. For example, `Therapist.__str__` can access a linked user and `Room.__str__` accesses its site.

The admin now uses:

- `list_select_related` on relevant `ModelAdmin` classes to preload related clients, therapists, rooms, sites and users for changelist rows.
- `SelectRelatedFieldListFilter`, with `TherapistRelatedFieldListFilter` and `RoomRelatedFieldListFilter` subclasses, to preload the relations used by filter-choice labels.

The following SQL query counts were independently verified in the existing local automated test environment:

| Scenario | 1 record | 8 records |
| --- | --- | --- |
| Appointment filter choices | 9 | 9 |
| Client filter choices | 6 | 6 |
| Appointment result rows | 9 | 9 |
| Client result rows | 6 | 6 |

In all four local tests, increasing the dataset from one to eight records left the query count unchanged.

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

The `seed_demo` management command provides:

- **Validation:** it checks the JSON structure, required fields, string and numeric types, dates, timezone-aware appointment datetimes, status values, foreign-key references, duplicate external IDs and duplicate client-guardian pairs. Model validation runs through `full_clean()`.
- **Transaction rollback:** the import runs inside `transaction.atomic()`. If any record fails, all records created during that run are rolled back.
- **Duplicate prevention:** the command looks up records by stable external codes, or by `(client, guardian)` for relationships. Re-importing identical data skips existing records and creates no duplicates.
- **Existing record conflict detection:** existing business fields are compared with the dataset. Matching records are skipped without changing primary keys or timestamps; conflicting records raise `CommandError` and roll back the import. Existing records are never overwritten or deleted.
- **`DEBUG=False` restriction:** the command refuses to run unless `DJANGO_DEBUG` is true. It does not bypass the setting.
- **Safe errors and summary output:** errors identify the collection, record code and field where available without printing personal details. A successful run reports created and skipped counts for each model.

## Getting Started

Prerequisites: Git, Docker Desktop with Docker Compose enabled, and PowerShell or a compatible shell. No host Python, PostgreSQL server or virtual environment is required. Run commands from the repository root, where `docker-compose.yml` lives.

### 1. Clone the repository and enter the project directory

```powershell
git clone https://github.com/dominic19950228/paediatric-ot-clinic-management.git
Set-Location .\paediatric-ot-clinic-management
```

### 2. Create and configure `.env`

Create a local environment file from the template:

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
```

Edit `.env` and replace every placeholder with local development values. `.env` is ignored by Git and excluded from the Docker build context.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django cryptographic signing key; use a long random value |
| `DJANGO_DEBUG` | Local development debug flag; set `true` to enable `seed_demo` |
| `POSTGRES_DB` | Database name, for example `ot_clinic_db` |
| `POSTGRES_USER` | Database role used by Django |
| `POSTGRES_PASSWORD` | Strong local database password |
| `POSTGRES_HOST` | Database hostname on the Compose network; keep `db` |
| `POSTGRES_PORT` | Database port; keep `5432` |

For example, generate a random hexadecimal value for `DJANGO_SECRET_KEY` in PowerShell (do not run this in a shared terminal):

```powershell
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
-join ($bytes | ForEach-Object { $_.ToString('x2') })
```

### 3. Start Docker Compose, apply migrations and import demo data

```powershell
docker compose up -d --build
docker compose ps
docker compose exec -T web python manage.py migrate
docker compose exec -T web python manage.py seed_demo
```

`web` waits for the `db` health check before starting and is published only on `127.0.0.1:8000`; PostgreSQL is not published to the host. `seed_demo` reads `clinic.json` from the project root by default. Use `--path` to import another validated JSON file. The command requires `DJANGO_DEBUG=true`; with `DEBUG` false it exits with an error and changes nothing.

### 4. Create a superuser interactively

```powershell
docker compose exec web python manage.py createsuperuser
```

You will be prompted for a username, email address and password. Do not commit credentials or place them in source files.

### 5. Open Django Admin

Open <http://localhost:8000/admin/> and sign in with the superuser account. The login page and admin interface are available only on localhost/127.0.0.1.

## Automated Testing

| Test suite | Tests |
| --- | --- |
| Client and Guardian tests | 17 |
| Appointment and Waitlist tests | 30 |
| Admin performance and access tests | 8 |
| Synthetic data import tests | 36 |
| **Total** | **91** |

All tests use Django's isolated test database, which is created and destroyed by the test runner. They do not touch the development database.

```powershell
# All clinic tests
docker compose exec -T web python manage.py test clinic
# Admin performance and access tests
docker compose exec -T web python manage.py test clinic.test_admin_performance
# Synthetic data import tests
docker compose exec -T web python manage.py test clinic.test_seed_demo
# Randomised test order
docker compose exec -T web python manage.py test clinic --shuffle
# Django system checks
docker compose exec -T web python manage.py check
```

The admin performance tests use `CaptureQueriesContext` to verify that query counts do not increase as data volume grows. The import tests use temporary JSON files and an explicit `DEBUG` override, and verify database state after both successful and failed imports.

## Security and Privacy

The current development prototype includes the following safeguards:

- **Django Authentication and CSRF protection:** Django Admin requires an authenticated staff account using Django's standard `auth.User`; Django's CSRF middleware is enabled with trusted origins limited to localhost development URLs. No custom role-based permissions layer has been implemented yet.
- **Environment-based configuration:** settings and secrets are read from environment variables. `.env` is ignored by Git and excluded from the Docker build context, and `.env.example` contains placeholders only.
- **Restricted network exposure:** Docker Compose publishes `web` on `127.0.0.1:8000` only, `ALLOWED_HOSTS` is limited to `localhost` and `127.0.0.1`, and the PostgreSQL service publishes no host port.
- **Synthetic data and validation:** the repository and demo dataset contain fictional data, and no real patient information should be entered. The importer validates input types, dates, timezone-aware datetimes, status values, references and duplicates, the database enforces the constraints above, and validation errors avoid exposing personal information.
- **Prototype scope:** this project is a development prototype and has not been assessed for production use with real healthcare information. No claim is made about legal or regulatory compliance.

## Project Structure

```text
.
├── backend/
│   ├── config/                    # asgi.py, settings.py, urls.py, wsgi.py
│   ├── clinic/
│   │   ├── management/commands/   # seed_demo.py
│   │   ├── migrations/            # 0001_initial.py, 0002_alter_waitlistentry_options.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── test_admin_performance.py
│   │   ├── test_seed_demo.py
│   │   ├── tests.py
│   │   └── views.py
│   ├── manage.py
│   └── requirements.txt
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── clinic.json
├── docker-compose.yml
├── generate.py
├── plan.md
└── README.md
```

Python package `__init__.py` files are omitted for brevity. The local `.env` file, Python caches, database volumes and other runtime artefacts are not tracked or shown.

## Roadmap

- [x] Milestone 1 — Database and Django Admin (Completed)
- [ ] Milestone 2 — Authentication and Authorisation (In progress)
- [ ] Milestone 3 — REST API Development
- [ ] Milestone 4 — Appointment Business Logic
- [ ] Milestone 5 — Waiting List Automation
- [ ] Milestone 6 — React Frontend
- [ ] Milestone 7 — Reporting and Analytics
- [ ] Milestone 8 — CI/CD and Deployment

## Development Notes

### Common Docker commands

Run these from the project root:

| Task | Command |
| --- | --- |
| Validate Compose configuration | `docker compose config --quiet` |
| Build and start services | `docker compose up -d --build` |
| Show containers and health | `docker compose ps` |
| Follow logs (all or web) | `docker compose logs -f` / `docker compose logs -f web` |
| Stop, remove or restart services | `docker compose stop` / `docker compose down` / `docker compose restart web` |
| Open a shell in the web container | `docker compose exec web bash` |
| Open Django shell | `docker compose exec web python manage.py shell` |
| Show migration state | `docker compose exec -T web python manage.py showmigrations clinic` |
| Check Django project | `docker compose exec -T web python manage.py check` |

Python files are bind-mounted into the `web` container, so edits reload automatically while `runserver` is running. Rebuild with `docker compose up -d --build` after changing `backend/requirements.txt`.

### Resetting local data

`docker compose down -v` removes the named PostgreSQL volume and deletes all local database data. Use it only when you deliberately want to reset the development database, then start the services and run migrations again:

```powershell
docker compose down -v
docker compose up -d --build
docker compose exec -T web python manage.py migrate
```

Never use this reset as part of routine validation or when data must be preserved.

### Troubleshooting

| Symptom | Check |
| --- | --- |
| `port is already allocated` for port 8000 | Run `Get-NetTCPConnection -LocalPort 8000 -State Listen` and stop the other process or container. |
| `no configuration file provided: not found` | Run commands from the project root containing `docker-compose.yml`. |
| `web` exits or restarts after startup | Inspect `docker compose logs web`; check for a missing or malformed `.env` value. |
| `db` is unhealthy | Inspect `docker compose logs db`; confirm `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` are set. |
| `Missing required environment variable` | Recreate `.env` from `.env.example`; Docker Compose loads it automatically. |
| Admin login returns HTTP 400 | Use `http://localhost:8000/...` or `http://127.0.0.1:8000/...`; other hostnames are rejected by `ALLOWED_HOSTS`. |
| Code changes do not reload | Confirm the file is under the project root and the container is running; then run `docker compose restart web`. |
