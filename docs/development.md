# Development guide

[Quick start](../README.md#run-locally) · [Authentication](authentication.md) · [Schema](data-model.md)

## Environment settings

Run commands from the repository root. Use [the template](../.env.example) for local values. Keep `.env` private and outside version control.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django cryptographic signing key. Use a long random value |
| `DJANGO_DEBUG` | Local development debug flag. Set `true` to enable `seed_demo` and `setup_demo_users`. Missing or blank values default to `false`. Invalid boolean values are rejected |
| `POSTGRES_DB` | Database name, for example `ot_clinic_db` |
| `POSTGRES_USER` | Database role used by Django |
| `POSTGRES_PASSWORD` | Strong local database password |
| `POSTGRES_HOST` | Database hostname on the Compose network. Keep `db` |
| `POSTGRES_PORT` | Database port. Keep `5432` |

Generate a random hexadecimal Django key in a private PowerShell terminal.

```powershell
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
-join ($bytes | ForEach-Object { $_.ToString('x2') })
```

## Setup commands

| Command after `docker compose exec -T web python manage.py` | Behaviour |
| --- | --- |
| `migrate` | Apply migrations before importing data or synchronising permissions |
| `seed_demo` | Read `clinic.json` from the project root. Use `--path` for an alternative file. Requires debug mode. |
| `setup_roles --dry-run` | Preview additions and removals on Owner, Receptionist and OT |
| `setup_roles` | Synchronise group permissions with [role definitions](../backend/clinic/roles.py) |
| `setup_demo_users --dry-run` | Check prerequisites and preview account and therapist changes without writes |

Run `docker compose exec web python manage.py setup_demo_users` interactively for password prompts. It requires debug mode, synchronised groups and an existing OT1. The accounts are `demo_owner`, `demo_receptionist`, `demo_ot1` and `demo_ot2`. OT2 can be created if missing. Matching accounts are retained. Investigate conflicts before rerunning.

## Test inventory

Version v0.3.0 contains **579** automated tests, including the 458 from M2. Django runs the suite against a separate PostgreSQL test database. The database role needs permission to create the test database.

| Area | Count |
| --- | ---: |
| Models and constraints | 47 |
| Seed import | 36 |
| Admin access, filters and performance | 21 |
| Role definitions and group synchronisation | 34 |
| Demo accounts and setup safeguards | 40 |
| API setup and health | 13 |
| Authentication API and security | 40 |
| Session expiry, cookies and environment settings | 22 |
| Role and therapist resolution | 34 |
| Record visibility across eight models | 149 |
| Effective role contract and live changes | 22 |
| **M2 subtotal** | **458** |
| Sydney calendar dates and daylight saving | 7 |
| Workspace permissions and session changes | 20 |
| Daily appointment queryset | 18 |
| Daily API responses, parameters and date boundaries | 27 |
| Daily API permissions, HTTP behaviour and live access changes | 31 |
| Client profiles and family contacts | 18 |
| **M3 additions** | **121** |
| **Total** | **579** |

```powershell
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py makemigrations --check --dry-run
docker compose exec -T web python manage.py migrate --check
docker compose exec -T web python manage.py test --shuffle=3601 --noinput
docker compose exec -T web python manage.py test clinic.test_api_daily_appointments clinic.test_api_client_profile
docker compose exec -T web python manage.py test clinic.test_admin_access_restrictions clinic.test_admin_performance
docker compose exec -T web python manage.py test clinic.test_auth_effective_role clinic.test_auth_effective_role_changes
docker compose exec -T web python manage.py test clinic.test_selectors_appointments
```

### Admin query regression checks

[Performance tests](../backend/clinic/test_admin_performance.py) compare a small dataset with eight rows or filter choices. The expected query count must stay flat or fall. Admin lists preload related objects with `list_select_related`. Custom filters also load the user behind a therapist and the site behind a room to avoid one query per label.

## Milestone 3 acceptance

At [fe302cd](https://github.com/dominic19950228/paediatric-ot-clinic-management/commit/fe302cd508b39d1aed1fcb89c3cc7a9ae7d842c2), a separate HTTP check ran against a temporary Django live server and a fresh PostgreSQL test database. The synthetic import, role setup and account setup ran twice. This one-off check is separate from the 579 test methods.

Use the [session walkthrough](authentication.md#try-a-session) with each demo account to compare these results for 5 May 2027. At noon in Sydney, count upcoming appointments by filtering confirmed rows to start times strictly after noon.

| Account | Schedule | C16 profile |
| --- | --- | --- |
| Owner, Receptionist, OT1 | Six rows matching the [OpenAPI demo](daily-appointments.openapi.json), four confirmed, three upcoming | Primary guardian G16 |
| OT2 | 200 with an empty array | 404 when requested directly |

The check also verified that logout and session expiry block both reads. Removing the Receptionist guardian grant blocked the profile while preserving the schedule. Restoring the grant restored access in the same session. With valid CSRF tokens, all 24 write attempts across both endpoints returned 405 and left the checked records unchanged.

### React integration

Use a same-origin API path for the first workspace. Follow the [session rules](authentication.md#client-handling) and use the [Sydney date contract](daily-appointments.md#time-and-ordering). Resolve the selected [profile](client-profile.md) from the returned client code. Clear stale details when the selection changes. Verify cookies, CSRF rotation and logout in the browser during M3.5.

## Deployment boundary

The Compose service uses Django's development server. Debug mode enables synthetic data setup. Disabling debug enables secure cookies and requires HTTPS for the intended deployment. Before deployment, review allowed hosts, trusted origins, proxy handling, HTTPS redirects, HSTS, secret management, audit logging and backup recovery. The following check runs with debug disabled for that process only.

```powershell
docker compose exec -T -e DJANGO_DEBUG=false web python manage.py check --deploy
```

The local configuration leaves HTTPS redirection and HSTS unset (W008 and W004). Resolve these in the deployment environment.

## Common Docker commands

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

**Data retention.** `docker compose down` normally preserves the named PostgreSQL volume. Adding `-v` deletes it and all local records. Never use volume deletion for routine validation.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `port is already allocated` for port 8000 | Run `Get-NetTCPConnection -LocalPort 8000 -State Listen` and identify the process using the port. |
| `no configuration file provided: not found` | Run commands from the project root containing `docker-compose.yml`. |
| `web` exits or restarts after startup | Inspect `docker compose logs web`. Check for a missing or malformed `.env` value. |
| `db` is unhealthy | Inspect `docker compose logs db`. Confirm `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` are set. |
| `Missing required environment variable` | Recreate `.env` from `.env.example`. Docker Compose loads it automatically. |
| Admin login returns HTTP 400 | Use `http://localhost:8000/...` or `http://127.0.0.1:8000/...`. Other hostnames are rejected by `ALLOWED_HOSTS`. |
| Code changes do not reload | Confirm the file is under the project root and the container is running. Then run `docker compose restart web`. |
