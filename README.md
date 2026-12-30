# Paediatric OT Clinic Management System

A Django and PostgreSQL prototype for a paediatric occupational therapy practice in Sydney. It models appointments, family contacts and waiting lists, with separate access rules for owners, receptionists and occupational therapists (OTs).

**v0.3.0 · Milestone 3 complete** · [Local setup](#run-locally) · [Authentication API](docs/authentication.md) · [Daily appointments](docs/daily-appointments.md) · [Client profiles](docs/client-profile.md) · [Access matrix](#who-can-see-what) · [Data model and ERD](docs/data-model.md) · [Development guide](docs/development.md)

> **Synthetic data only.** This is a local development project. Use fictional accounts and records throughout.

## The workflow

A family cancels a Wednesday appointment at 4 pm. The receptionist needs to find a child who can attend at that site, identify the right guardian and offer the slot without double-booking it. A therapist looking up a shared guardian should only see relationships for children in their care.

| Available today | Planned workflow |
| --- | --- |
| Browse and edit synthetic records in Django Admin as a system administrator | Run a daily schedule from a role-specific React workspace |
| Sign in through a session API and check the current workspace role | Open a client profile from the React schedule |
| Read a Sydney day of appointments and look up authorised family contacts by client code | Cancel appointments, rank candidates and record an offer or refusal |
| Import a repeatable demo week into PostgreSQL | Recheck availability and commit a single successful booking under concurrent requests |

The [A18 walkthrough](docs/data-model.md#a18-acceptance-scenario) gives the exact slot, expected candidates and acceptance criteria. With a signed-in business account, use the [daily appointments API](docs/daily-appointments.md) to read the schedule. For the seeded week, `GET /api/v1/appointments/?date=2027-05-05` returns six appointments for OT1 and an empty list for OT2.

### Follow an appointment to a family contact

Run the [PowerShell walkthrough](docs/authentication.md#try-a-session) after setup. It uses the same session for both reads.

| Request | Expected result for `demo_ot1` |
| --- | --- |
| [`GET /api/v1/appointments/?date=2027-05-05`](docs/daily-appointments.md) | A13 through A18 in order. At noon in Sydney, four are confirmed and three of those start later that day. A16 is next. |
| [`GET /api/v1/clients/C16/`](docs/client-profile.md) | The child identified by A16's `client.code`, with G16 as the primary contact |

With `demo_ot2`, the same day returns HTTP 200 with no rows and the C16 lookup returns HTTP 404. An account that loses contact access can still read its authorised schedule. See the [daily schedule OpenAPI examples](docs/daily-appointments.openapi.json).

## Run locally

Use Git, Docker Desktop with Compose, and PowerShell. The containers supply Python and PostgreSQL.

```powershell
git clone https://github.com/dominic19950228/paediatric-ot-clinic-management.git
Set-Location .\paediatric-ot-clinic-management
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
```

Replace the placeholders in `.env` with a random Django secret, a database username and a separate database password. Keep `POSTGRES_HOST=db`, `POSTGRES_PORT=5432` and `DJANGO_DEBUG=true` for this local demo. See [environment settings](docs/development.md#environment-settings) for details.

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose exec -T web python manage.py migrate
docker compose exec -T web python manage.py seed_demo
docker compose exec -T web python manage.py setup_roles --dry-run
docker compose exec -T web python manage.py setup_roles
docker compose exec -T web python manage.py setup_demo_users --dry-run
docker compose exec web python manage.py setup_demo_users
docker compose exec web python manage.py createsuperuser
```

Run the last two commands interactively. Choose distinct credentials for the system administrator. On an existing database, review the role preview before applying changes as synchronisation can remove permissions.

1. Open [Health](http://127.0.0.1:8000/api/v1/health/) and expect `{"status":"ok"}`. This checks the web process only.
2. Sign in to [Django Admin](http://127.0.0.1:8000/admin/) with the **superuser**. Search Appointments for `A18` and waitlist entries for `C32`.
3. Try the [session walkthrough](docs/authentication.md#try-a-session) with `demo_ot1`. Expect `effective_role` to be `OT`. The four demo business accounts use the API and cannot enter Admin.

The web service binds to host loopback on port 8000. PostgreSQL runs on the internal Compose network. Stop with `docker compose stop`. See [troubleshooting](docs/development.md#troubleshooting) for startup issues.

## Architecture

```mermaid
flowchart LR
    AdminUser[System administrator] --> Admin[Django Admin]
    Consumer[API client] --> API[DRF session endpoints]
    API --> Profile[User profile]
    Profile --> Access[Role and therapist resolution]
    Consumer --> Schedule[Daily appointments]
    Consumer --> Client[Client profile and contacts]
    Schedule --> Permissions[Workspace and endpoint permissions]
    Client --> Permissions
    Permissions --> Selectors[Record selectors]
    Selectors --> Access
    Access --> ORM[Django ORM]
    Selectors --> ORM
    Admin --> ORM
    ORM --> DB[(PostgreSQL 16)]
```

The API and Admin share Django authentication. Admin has an independent entry policy. The profile reports workspace eligibility. Both clinic endpoints check the current group permissions before using selectors to limit records and nested data. Booking changes are planned for M4.

| Layer | Implementation |
| --- | --- |
| Runtime | Python 3.12, Docker Compose, PostgreSQL 16 |
| Backend | Django 5.2.20, Django REST Framework 3.18.3, psycopg 3.3.11 · [dependencies](backend/requirements.txt) |
| Authentication | [Session views](backend/clinic/api/auth_views.py), [profile serializer](backend/clinic/api/auth_serializers.py), [Admin gate](backend/config/admin_site.py) |
| Read API | [Routes](backend/clinic/api/urls.py), [endpoint permissions](backend/clinic/api/permissions.py), [daily schedule](backend/clinic/api/appointment_views.py), [client profile](backend/clinic/api/client_views.py) |
| Authorisation | [Role definitions](backend/clinic/roles.py), [identity resolution](backend/clinic/access.py), [record selectors](backend/clinic/selectors.py) |
| Data | [Models](backend/clinic/models.py), [admin configuration](backend/clinic/admin.py), [setup and import commands](backend/clinic/management/commands/) |

## Who can see what

These are **read selector** results for eligible accounts with the configured group permissions. Each selector checks its own view permission on the recognised business group. Direct user grants and unrelated groups cannot substitute for a missing group permission.

| Record | Owner | Receptionist | OT with linked profile |
| --- | --- | --- | --- |
| Client | All | All | Active clients assigned to that OT |
| Guardian | All, including unlinked | All, including unlinked | Linked to at least one visible client, once per guardian |
| ClientGuardian | All | All | Primary and secondary links for visible clients only |
| Appointment | All | All | Visible client **and** matching appointment therapist, all statuses |
| WaitlistEntry | All statuses | All statuses | None, even with an extra grant |
| Site | All | All | All |
| Room | All | All | All sites, independent of site view permission |
| Therapist | All | All | All profiles, including unlinked profiles and those linked to inactive users |

**Shared guardian example.** In the [test fixtures](backend/clinic/selector_test_base.py), G01 is linked to C01 and C03. OT1 and OT2 can both see G01. OT1 sees the link to C01, while OT2 sees the link to C03. A response that expands every relationship on G01 would disclose another therapist’s client.

**Permission dependencies.** ClientGuardian requires all three view permissions for the link, guardian and client. OT guardian reads require the same three. Owner and reception staff can read guardians with the guardian permission alone. Appointments and waiting lists also require client visibility.

**Model grants.** Owner has add/change grants across all eight models. Receptionist has them for clients, guardians, their links, appointments and waiting lists. OT has them for appointments only. No business group receives delete grants. These grants do not provide clinic write endpoints or define which scheduling actions a user may perform.

**Admin access.** Only active staff superusers can sign in or access protected Admin views. A staff flag alone does not qualify. Superusers receive no business workspace role. See [role changes and session behaviour](docs/authentication.md#workspace-eligibility).

## Verification

```powershell
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py makemigrations --check --dry-run
docker compose exec -T web python manage.py migrate --check
docker compose exec -T web python manage.py test --shuffle=3601 --noinput
```

**579 automated tests** pass at v0.3.0. The [test inventory](docs/development.md#test-inventory) breaks down the 458 tests from M2 and 121 added in M3. See the [HTTP acceptance results](docs/development.md#milestone-3-acceptance) for the separate session walkthrough.

## Roadmap

| Milestone | Status and acceptance target |
| --- | --- |
| M1 · Data and Admin | Complete. Eight models, integrity checks, admin search and repeatable import |
| M2 · Authentication and authorisation | Complete. Session API, role resolution, restricted Admin and scoped reads |
| M3 · Clinic REST API | Complete. Read-only Sydney daily appointments, client profiles and authorised family contacts |
| M3.5 · React workspace | Next. Build sign-in, session handling, a read-only daily schedule and family contacts |
| M4 · Scheduling | Add booking, rescheduling and cancellation controls. Validate writes, prevent overlaps and audit changes |
| M5 · Waiting list | Build the waiting list UI and API. Demonstrate A18 replacement and handle concurrent bookings |
| M6 · Frontend refinement and UX testing | Test staff workflows, accessibility and responsive layouts, then refine the interface |
| M7 · Reporting | Define completed hours, cancellations and waiting demand |
| M8 · Delivery | Introduce CI earlier with feature work, then validate deployment and recovery |

[Original discovery notes and acceptance scenarios](plan.md) are in Traditional Chinese. [Milestone 1 build brief](M1-Cline.md) preserves the initial project scope.
