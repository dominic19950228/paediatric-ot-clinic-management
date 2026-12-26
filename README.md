# Paediatric OT Clinic Management System

## Overview

The Paediatric OT Clinic Management System is a personal development project for a small paediatric occupational therapy practice. It provides a Django Admin interface backed by PostgreSQL to record and manage core clinic reference data: sites, rooms, therapists, clients, guardians, appointments and waiting-list entries.

The current implementation focuses on reliable data storage, administrative workflows and data integrity. Clinic staff can use Django Admin to search, filter and maintain records, while a management command imports a synthetic demonstration dataset. All data in this repository is fictional and is intended for development and portfolio use only.

## Project Status

- **Milestone 1 — Database and Django Admin:** completed.
- **Milestone 2 — Authentication and Authorisation:** in progress.

Milestone 1 provides the clinic data model, Django Admin configuration, database constraints, query optimisation and a tested synthetic data importer. The current Milestone 2 work adds Django REST Framework integration, a session-based authentication API with CSRF protection, business roles backed by Django Groups and model-level permissions, session expiration and cookie security settings, and automated authentication and security tests.

Appointment booking rules, waiting-list automation, clinic business REST API endpoints, a React frontend and reporting remain planned for later milestones. Object-level permissions are planned for the remaining work of Milestone 2.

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
- Session-based authentication API (login, logout, current user, CSRF token)
- CSRF protection for anonymous and authenticated API requests
- Business roles (Owner, Receptionist, OT) backed by Django Groups and model-level permissions
- Role and demo-user management commands
- Session expiration policy and hardened session/CSRF cookie configuration
- Automated database, authentication and security regression testing

These features are currently available through Django Admin, the `seed_demo` management command and the `/api/v1/` REST endpoints. They provide data storage, validation, administration and session authentication, not a complete clinical workflow. Scheduling rules, waiting-list automation, business API endpoints, object-level permissions and patient-facing features are not yet implemented.

## Technology Stack

| Status | Technologies |
| --- | --- |
| Implemented | Python 3.12, Django 5.2.20, Django REST Framework 3.18.3, PostgreSQL 16, psycopg[binary] 3.3.11, Docker, Docker Compose, Django Authentication, Django TestCase |
| Planned | React, TypeScript, Tailwind CSS, GitHub Actions |

Python is run inside the `web` container. The setup instructions use Git, Docker Desktop with Docker Compose and PowerShell.

## System Architecture

The implemented system combines a server-rendered Django Admin interface with a JSON REST API under `/api/v1/`. There is no React frontend in the implemented architecture.

```mermaid
flowchart LR
    Browser["Browser<br/>Django Admin UI"]
    Client["HTTP client<br/>REST API consumer"]
    subgraph Web["web container"]
        Admin["Django Admin"]
        API["Django REST Framework<br/>/api/v1/"]
        Auth["Django Authentication<br/>session auth"]
        Groups["Django Groups<br/>model permissions"]
        ORM["Django ORM<br/>clinic models"]
        Seed["seed_demo<br/>management command"]
        Setup["setup_roles and<br/>setup_demo_users<br/>management commands"]
    end
    DB[("PostgreSQL 16<br/>db container")]
    JSON["Synthetic JSON dataset<br/>clinic.json"]

    Browser -->|"HTTP on localhost:8000"| Admin
    Client -->|"HTTP on localhost:8000"| API
    Admin --> Auth
    API --> Auth
    Auth --> Groups
    Admin --> ORM
    Groups --> ORM
    Auth --> ORM
    ORM -->|"SQL via psycopg"| DB
    JSON --> Seed
    Seed --> ORM
    Setup --> ORM
```

Django Admin and the REST API run in the `web` container. The API uses Django's session authentication and CSRF protection; business roles are stored as Django Groups whose model-level permissions are enforced through Django's standard authorisation machinery. Database access goes through the Django ORM and psycopg to PostgreSQL in the `db` container. The `seed_demo` command reads the synthetic JSON dataset and imports records through the same models; `setup_roles` synchronises the business role groups and `setup_demo_users` creates the synthetic demo accounts.

## API Endpoints

The authentication endpoints return JSON responses, except that a successful logout returns an empty HTTP 204 response. The health endpoint returns JSON by default and may additionally expose the browsable API renderer when `DEBUG` is enabled.

| Method | Endpoint | Authentication | CSRF required | Purpose | Success status |
| --- | --- | --- | --- | --- | --- |
| GET | `/api/v1/health/` | None | No | Lightweight liveness check (does not access the database) | 200 |
| GET | `/api/v1/auth/csrf/` | None | No | Issue a masked CSRF token and set the CSRF cookie | 200 |
| POST | `/api/v1/auth/login/` | None | Yes | Establish a Django session for valid credentials | 200 |
| GET | `/api/v1/auth/me/` | Session | No (safe method) | Return the authenticated user's profile | 200 |
| POST | `/api/v1/auth/logout/` | Session | Yes | Invalidate the current session | 204 |

### Session authentication flow

1. `GET /api/v1/auth/csrf/` and retain the CSRF cookie.
2. `POST /api/v1/auth/login/` with the username and password as JSON. Send the masked `csrfToken` from the JSON response in the `X-CSRFToken` header together with the corresponding CSRF cookie; the masked token does not need to equal the raw cookie value.
3. Retain the authenticated session cookie and the refreshed CSRF token returned by the login response.
4. `GET /api/v1/auth/me/` to retrieve the authenticated user's profile.
5. `POST /api/v1/auth/logout/` with the current CSRF token to invalidate the session.

Example payloads and responses (synthetic values):

CSRF token response — `GET /api/v1/auth/csrf/`:

```json
{ "csrfToken": "<masked-csrf-token>" }
```

Login request — `POST /api/v1/auth/login/`:

```json
{ "username": "demo_ot1", "password": "<user-supplied-password>" }
```

Successful login response — `POST /api/v1/auth/login/`:

```json
{
    "user": {
        "id": 1,
        "username": "demo_ot1",
        "first_name": "Demo",
        "last_name": "Therapist One",
        "roles": ["OT"],
        "therapist_code": "OT1"
    },
    "csrfToken": "<fresh-masked-csrf-token>"
}
```

Current-user response — `GET /api/v1/auth/me/`:

```json
{
    "id": 1,
    "username": "demo_ot1",
    "first_name": "Demo",
    "last_name": "Therapist One",
    "roles": ["OT"],
    "therapist_code": "OT1"
}
```

The user profile exposes only `id`, `username`, `first_name`, `last_name`, recognised business `roles` and `therapist_code`. Passwords, password hashes, email addresses, session identifiers, staff and superuser flags, and permission internals are never returned. `therapist_code` is `null` when the user has no linked therapist profile.

### Response codes

| Code | Meaning on these endpoints |
| --- | --- |
| 200 OK | Successful read or login |
| 204 No Content | Successful logout (empty body) |
| 400 Bad Request | Missing, empty or invalid login fields, or unexpected fields in the login payload |
| 401 Unauthorized | Unknown username, incorrect password or inactive account (single generic message) |
| 403 Forbidden | Missing or invalid CSRF token, or unauthenticated access to a protected endpoint |
| 405 Method Not Allowed | Unsupported HTTP method on an endpoint |
| 406 Not Acceptable | Authentication endpoint request accepts only response formats other than JSON |

## Business Roles and Permissions

Three business roles are defined in `clinic.roles.Role` and stored as Django Groups:

| Role | Model-level permissions (summary) |
| --- | --- |
| Owner | View, add and change permissions across clinic models |
| Receptionist | View permissions across clinic models; add/change for clients, guardians, client-guardian links, appointments and waitlist entries |
| OT | View permissions for sites, rooms, therapists, clients, guardians, client-guardian links and appointments; add/change for appointments only |

Django Groups and model permissions provide the current authorisation foundation. Group membership is managed through Django Admin or the management commands described below. Object-level restrictions — for example limiting an OT to individually assigned clients and appointments — are planned for the remaining Milestone 2 work and are not yet enforced. The Owner role is a business role only: it does not imply Django superuser status, and business role membership does not grant Django Admin access by itself.

### Management commands

- `python manage.py setup_roles` synchronises the Owner, Receptionist and OT groups with their configured model-level permissions. It supports `--dry-run` to report changes without writing.
- `python manage.py setup_demo_users` creates four fixed synthetic development accounts (one per role plus a second OT account), links the OT accounts to `OT1`/`OT2` therapist profiles, and prompts for passwords interactively. It supports `--dry-run`, is idempotent, and creates the missing `OT2` therapist profile when required.

`setup_demo_users` prerequisites and behaviour:

- `DJANGO_DEBUG` must be `true`; the command refuses to run otherwise.
- The required business groups must already exist with their expected permissions, so `setup_roles` must be run first.
- The `OT1` therapist record must already exist; `seed_demo` provides it. `OT2` may be created when missing.
- New account password setup requires an interactive terminal because passwords are requested without echo.

Recommended local setup sequence (run from the project root):

```powershell
docker compose exec -T web python manage.py migrate
docker compose exec -T web python manage.py seed_demo
docker compose exec -T web python manage.py setup_roles
docker compose exec -T web python manage.py setup_demo_users --dry-run
# Interactive password prompts require a TTY, so omit -T here
docker compose exec web python manage.py setup_demo_users
```

## Session and CSRF Security

The API uses Django's database-backed sessions and CSRF middleware. Relevant settings in `backend/config/settings.py`:

| Setting | Value | Purpose |
| --- | --- | --- |
| `SESSION_COOKIE_HTTPONLY` | `True` | Session cookie is not readable by client-side script |
| `CSRF_COOKIE_HTTPONLY` | `True` | CSRF cookie is not readable by script; tokens are obtained via JSON responses instead |
| `SESSION_COOKIE_SAMESITE` / `CSRF_COOKIE_SAMESITE` | `"Lax"` | Cookies are sent on same-site requests and top-level navigations |
| `SESSION_COOKIE_PATH` / `CSRF_COOKIE_PATH` | `"/"` | Cookies are sent for all application paths |
| `SESSION_COOKIE_AGE` | `1800` | Server-side session expires 30 minutes after last activity |
| `SESSION_SAVE_EVERY_REQUEST` | `True` | Eligible requests refresh the session expiry (sliding expiry) |
| `SESSION_EXPIRE_AT_BROWSER_CLOSE` | `True` | Requests a browser-session cookie rather than a persistent cookie |
| `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` | `not DEBUG` | Secure attribute enabled outside development |

Behaviour notes:

- Sessions expire 30 minutes after the last eligible HTTP request; the expiry slides forward with activity. Background requests such as polling or prefetching may also extend a session, so this is not a strict human-inactivity timeout.
- `SESSION_EXPIRE_AT_BROWSER_CLOSE` asks the browser for a session cookie, but browser session restoration may preserve cookies; it does not guarantee server-side invalidation on browser close.
- `HttpOnly` reduces the exposure of cookies to script-based attacks but does not prevent XSS by itself. `SameSite` complements CSRF validation rather than replacing it.
- CSRF tokens are returned as masked tokens in JSON responses; login rotates the CSRF secret and returns a fresh token, and successful login also rotates the session key. Logout flushes the session so it cannot be reused.
- Authentication responses include `Cache-Control: no-store` protections.
- `SESSION_COOKIE_SECURE`/`CSRF_COOKIE_SECURE` are enabled when `DEBUG` is false, so production deployments require HTTPS. The `Secure` attribute controls cookie transmission only; it does not configure HTTPS or perform HTTP-to-HTTPS redirects.

| Setting | Development (`DJANGO_DEBUG=true`) | Production (`DJANGO_DEBUG=false`) |
| --- | --- | --- |
| `DEBUG` | `True` | `False` |
| `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | `False` (plain HTTP on localhost) | `True` (requires HTTPS) |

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
| `DJANGO_DEBUG` | Local development debug flag; set `true` to enable `seed_demo` and `setup_demo_users`. Missing or blank values default to `false`; invalid boolean values are rejected |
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

The complete clinic test suite contains 240 test methods.

| Test suite | Tests |
| --- | --- |
| Authentication API (`test_auth_api`) | 23 |
| Authentication security (`test_auth_api_security`) | 17 |
| Cookie security (`test_cookie_security`) | 4 |
| Session expiration (`test_session_expiration`) | 10 |
| Environment settings (`test_environment_settings`) | 8 |
| Other clinic tests (models, admin, roles, demo data, API setup) | 178 |
| **Total** | **240** |

Database-backed tests use Django's isolated test database, which is created and destroyed by the test runner; they do not touch the development database. The environment settings tests run `config.settings` in isolated Python subprocesses and do not require database access.

```powershell
# All clinic tests
docker compose exec -T web python manage.py test clinic
# Authentication API tests
docker compose exec -T web python manage.py test clinic.test_auth_api
# Authentication security tests
docker compose exec -T web python manage.py test clinic.test_auth_api_security
# Cookie security tests
docker compose exec -T web python manage.py test clinic.test_cookie_security
# Session expiration tests
docker compose exec -T web python manage.py test clinic.test_session_expiration
# Environment settings tests
docker compose exec -T web python manage.py test clinic.test_environment_settings
# Admin performance and access tests
docker compose exec -T web python manage.py test clinic.test_admin_performance
# Synthetic data import tests
docker compose exec -T web python manage.py test clinic.test_seed_demo
# Randomised test order
docker compose exec -T web python manage.py test clinic --shuffle
# Django system checks
docker compose exec -T web python manage.py check
```

The admin performance tests use `CaptureQueriesContext` to verify that query counts do not increase as data volume grows. The authentication tests exercise the real session and CSRF flow with synthetic accounts and `APIClient(enforce_csrf_checks=True)`. The import tests use temporary JSON files and an explicit `DEBUG` override, and verify database state after both successful and failed imports.

## Security and Privacy

The current development prototype includes the following safeguards:

- **Django Authentication, session API and CSRF protection:** Django Admin requires an authenticated staff account using Django's standard `auth.User`. The `/api/v1/auth/` endpoints use database-backed sessions with explicit CSRF validation for anonymous and authenticated requests, masked CSRF tokens delivered in JSON, session and CSRF rotation on login, session invalidation on logout, a 30-minute sliding session expiry and hardened cookie attributes. Business roles are modelled as Django Groups with model-level permissions; object-level restrictions are not yet implemented.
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
│   │   ├── api/                   # urls.py, views.py, auth_views.py, auth_serializers.py
│   │   ├── management/commands/   # seed_demo.py, setup_roles.py, setup_demo_users.py
│   │   ├── migrations/            # 0001_initial.py, 0002_alter_waitlistentry_options.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── roles.py
│   │   ├── test_admin_performance.py
│   │   ├── test_api_setup.py
│   │   ├── test_auth_api.py
│   │   ├── test_auth_api_security.py
│   │   ├── test_cookie_security.py
│   │   ├── test_environment_settings.py
│   │   ├── test_roles.py
│   │   ├── test_seed_demo.py
│   │   ├── test_session_expiration.py
│   │   ├── test_setup_demo_users.py
│   │   ├── test_setup_demo_users_security.py
│   │   ├── test_setup_roles.py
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
- [ ] Milestone 3 — REST API Development (further clinic business endpoints)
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
