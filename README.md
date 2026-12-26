# Paediatric OT Clinic Management System

Django backend for the Paediatric OT Clinic Management System.

This repository is currently at **Milestone 1, Task 1**: the initial local
development environment only. It provides a Django 5.2 project (`config`)
running in Docker Compose against PostgreSQL 16. There are no clinic models,
APIs, React frontend, or demo-data imports yet.

## Tech stack

| Component | Version / choice |
| --- | --- |
| Python | 3.12 (slim Docker image) |
| Django | 5.2.x (pinned in `backend/requirements.txt`) |
| Database | PostgreSQL 16 (`postgres:16`) |
| Database driver | `psycopg[binary]` 3.x |
| Orchestration | Docker Compose, project name `ot-clinic` |
| Time zone | `Australia/Sydney` (`USE_TZ = True`, timestamps stored in UTC) |
| Auth user | Django's standard `auth.User` |

Python is **only** run inside the `web` container. Nothing needs to be
installed on the Windows host beyond Docker Desktop and PowerShell.

## Project structure

```text
.
├── backend/
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py       # PostgreSQL-only settings, read from env vars
│   │   ├── urls.py           # /admin/ only for now
│   │   ├── asgi.py
│   │   └── wsgi.py
│   ├── manage.py
│   └── requirements.txt      # Django 5.2.x + psycopg[binary] 3.x
├── Dockerfile                # python:3.12-slim web image
├── docker-compose.yml        # web + db services, named volume, health check
├── .env                      # local secrets (untracked, never committed)
├── .env.example              # placeholder template
├── .gitignore
├── .dockerignore             # keeps .env, caches, Git metadata out of builds
├── README.md
├── clinic.json               # existing demo data (unchanged)
├── generate.py               # existing demo data generator (unchanged)
├── plan.md                   # existing project plan (unchanged)
└── M1-Cline.md               # existing task notes (unchanged)
```

At runtime:

- The whole project is bind-mounted at `/app` in the `web` container.
- The working directory is `/app/backend` (where `manage.py` lives).
- `web` is published on `127.0.0.1:8000` only, so the dev server is not
  reachable from other machines.
- `db` has no published port. It is reachable only from `web` over the
  internal Compose network at host `db:5432`.
- PostgreSQL data lives in the named volume `ot-clinic-postgres-data`.

## Prerequisites

- Windows 11 with PowerShell
- Docker Desktop installed and running (Linux containers)
- No host Python, PostgreSQL, or virtual environment is required

Check Docker from PowerShell:

```powershell
docker --version
docker compose version
docker info --format '{{.ServerVersion}}'
```

## Environment variables

All local configuration is read from environment variables. Docker Compose
loads them from `.env` in the project root.

| Variable | Purpose | Example / placeholder |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Django cryptographic signing key | long random string |
| `DJANGO_DEBUG` | Development debug flag (`true` / `false`) | `true` |
| `POSTGRES_DB` | Database name | `ot_clinic_db` |
| `POSTGRES_USER` | Database role used by Django | `ot_clinic` |
| `POSTGRES_PASSWORD` | Database password | strong random string |
| `POSTGRES_HOST` | Database hostname on the Compose network | `db` |
| `POSTGRES_PORT` | Database port | `5432` |

`.env.example` contains placeholders only. `.env` is ignored by Git and
excluded from the Docker build context. Never commit `.env` or paste its
values into chat, tickets, or logs.

## First-time setup (PowerShell)

Run all commands from the project root:

```powershell
Set-Location "D:\Projects\Paediatric OT Clinic Management System"
```

### 1. Create `.env` (only if it does not exist yet)

A local `.env` with randomly generated secrets is already prepared for this
workspace. On a fresh checkout, create it from the template:

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
```

Then edit `.env` and replace every placeholder (`replace-with-...`) with your
own values. For example, generate random hex strings with PowerShell and
paste them into `.env` (the command below prints the generated value, so do
not run it in a shared terminal):

```powershell
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
-join ($bytes | ForEach-Object { $_.ToString('x2') })
```

Keep `POSTGRES_HOST=db` and `POSTGRES_PORT=5432` for Docker Compose, and keep
`POSTGRES_DB=ot_clinic_db`.

### 2. Validate the Compose file

```powershell
docker compose config --quiet
```

No output and exit code 0 means the configuration and variables are valid.
Do not use plain `docker compose config` in shared logs, because it renders
the interpolated secret values.

### 3. Build and start the services

```powershell
docker compose up -d --build
```

`web` waits for the `db` health check (`pg_isready`) before starting.

### 4. Apply built-in Django migrations

```powershell
docker compose exec web python manage.py migrate
```

If PowerShell reports `no configuration file provided: not found`, it is not
in the project root; `Set-Location` back to the folder that contains
`docker-compose.yml` and retry.

### 5. Check the project and service health

```powershell
docker compose exec web python manage.py check
docker compose ps
```

`docker compose ps` should show `db` as `healthy` and `web` as `Up`, with only
`web` publishing `127.0.0.1:8000->8000/tcp`.

### 6. Open Django Admin

- Login page: <http://localhost:8000/admin/login/>
- It should return HTTP 200 even before any account exists.
- Django Admin needs a user account before you can sign in. Create one
  interactively (you will be prompted for a username, email, and password;
  do not put the password in chat or source files):

```powershell
docker compose exec web python manage.py createsuperuser
```

## Common Docker commands

All commands are run from the project root in PowerShell.

| Task | Command |
| --- | --- |
| Validate Compose config | `docker compose config --quiet` |
| Build images and start in background | `docker compose up -d --build` |
| Rebuild the web image from scratch | `docker compose build --no-cache web` |
| Show containers, ports, and health | `docker compose ps` |
| Follow logs for all services | `docker compose logs -f` |
| Follow web logs only | `docker compose logs -f web` |
| Follow database logs only | `docker compose logs -f db` |
| Stop containers (keeps database volume) | `docker compose stop` |
| Start existing containers again | `docker compose start` |
| Stop and remove containers/network (keeps volume) | `docker compose down` |
| Restart just Django | `docker compose restart web` |
| Open a shell in the web container | `docker compose exec web bash` |
| Run Django management commands | `docker compose exec web python manage.py <command>` |
| Run system checks | `docker compose exec web python manage.py check` |
| Apply migrations | `docker compose exec web python manage.py migrate` |
| Create new migrations (once apps/models exist) | `docker compose exec web python manage.py makemigrations` |
| Show migration state | `docker compose exec web python manage.py showmigrations` |
| Django interactive shell | `docker compose exec web python manage.py shell` |
| Open `psql` in the database container | `docker compose exec db psql -U ot_clinic -d ot_clinic_db` |
| Check database readiness | `docker compose exec db pg_isready -U ot_clinic -d ot_clinic_db` |
| Ping PostgreSQL with Django's driver | `docker compose exec web python manage.py shell -c "from django.db import connection; c = connection.cursor(); c.execute('SELECT 1'); print(c.fetchone())"` |

Use the `POSTGRES_USER` and `POSTGRES_DB` values from your own `.env` in the
`psql` / `pg_isready` commands. If `psql` asks for a password, enter the
`POSTGRES_PASSWORD` from `.env` locally.

### Resetting the database (destructive)

Only do this when you deliberately want to wipe all local database data:

```powershell
docker compose down -v
docker compose up -d --build
docker compose exec web python manage.py migrate
```

`docker compose down -v` deletes the named volume `ot-clinic-postgres-data`.
Never use it as part of routine validation, and never delete database
volumes while demo or clinic data must be kept.

## Code reloading during development

`web` runs `python manage.py runserver 0.0.0.0:8000` without `--noreload`, so
Django's autoreloader restarts when Python files change. Because the project
is bind-mounted at `/app`, edits made in VS Code on Windows are picked up in
the container without rebuilding. Rebuild the image only when dependencies
in `backend/requirements.txt` change:

```powershell
docker compose up -d --build
```

## How the configuration works

- `backend/config/settings.py` uses only `django.db.backends.postgresql`.
  There is no SQLite fallback. Missing required variables raise
  `ImproperlyConfigured` naming the missing key (never its value).
- `ALLOWED_HOSTS` is limited to `localhost` and `127.0.0.1`.
- `AUTH_USER_MODEL` is Django's standard `auth.User`.
- `TIME_ZONE = "Australia/Sydney"` and `USE_TZ = True`; the database stores
  timestamps in UTC and local times are rendered in Sydney time.
- The `db` service health check runs `pg_isready` for the configured user and
  database. `web` starts only after the database reports healthy.
- `.env` is listed in both `.gitignore` and `.dockerignore`.

## Scope and next steps

This task intentionally stops at the initial environment. Not yet included:

- clinic app or clinic database models
- REST APIs
- React frontend
- demo data import (`seed_demo`)

The existing `clinic.json`, `generate.py`, `plan.md`, and `M1-Cline.md` are
kept unchanged.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `port is already allocated` for 8000 | `Get-NetTCPConnection -LocalPort 8000 -State Listen`; stop the other process or container. |
| `web` exits or restarts right after start | `docker compose logs web`; usually a missing or malformed `.env` value. |
| `db` is `unhealthy` | `docker compose logs db`; confirm `.env` has `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` set. |
| `Missing required environment variable` | Recreate `.env` from `.env.example` and run through Compose, which loads `.env`. |
| Admin login returns 400 | Use `http://localhost:8000/...` or `http://127.0.0.1:8000/...`; other hostnames are rejected by `ALLOWED_HOSTS`. |
| Code changes do not reload | Confirm the file is under the project root and the container is running; restart with `docker compose restart web`. |
