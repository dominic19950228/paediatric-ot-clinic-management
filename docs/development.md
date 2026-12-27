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

The M2 baseline contains **458** automated tests. Django runs the suite against a separate PostgreSQL test database. The database role needs permission to create the test database.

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
| **Total** | **458** |

```powershell
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py makemigrations --check --dry-run
docker compose exec -T web python manage.py migrate --check
docker compose exec -T web python manage.py test --shuffle=27432
docker compose exec -T web python manage.py test clinic.test_admin_access_restrictions clinic.test_admin_performance
docker compose exec -T web python manage.py test clinic.test_auth_effective_role clinic.test_auth_effective_role_changes
docker compose exec -T web python manage.py test clinic.test_selectors_appointments
```

### Admin query regression checks

[Performance tests](../backend/clinic/test_admin_performance.py) compare a small dataset with eight rows or filter choices. The expected query count must stay flat or fall. Admin lists preload related objects with `list_select_related`. Custom filters also load the user behind a therapist and the site behind a room to avoid one query per label.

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
