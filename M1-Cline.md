# OT Clinic Manager — Milestone 1

Open the project root (D:\Projects\Paediatric OT Clinic Management System) as your VS Code workspace. Give Cline one block per task. Read the result before proceeding. If a check fails, keep the output for review.

## 1 — Django + PostgreSQL

~~~text
Work only inside the project root (D:\Projects\Paediatric OT Clinic Management System) (it contains plan.md, clinic.json and generate.py). Keep those files unchanged. Windows PowerShell host. Quote paths with spaces. Set Compose project name to ot-clinic. Do not create another project subfolder. Do only task 1. No git commits, deleting data, React, APIs or clinic models. Never print secrets or read existing .env contents.

Scaffold Paediatric OT Clinic Management System using Docker Compose services web (Python 3.12 slim, Django 5.2.x, psycopg[binary] 3.x) and db (PostgreSQL 16, named volume, pg_isready health check, no published DB port). Bind web to 127.0.0.1:8000, mount the project at /app, work in /app/backend. Put manage.py there, settings in config. Use Django's standard User and a separate Therapist profile later. Configure PostgreSQL only, USE_TZ=True, Australia/Sydney, local hosts only. Include .gitignore and .dockerignore excluding .env, caches and git metadata from builds. Provide .env.example with placeholders and create local .env only if missing with randomly generated local secrets, never expose values in chat. No credentials in source. Use environment variables in Django. Document startup in README.

Use Docker for Python commands, not host Python. Check docker version, docker compose config --quiet, docker compose up -d --build, docker compose exec web python manage.py migrate, docker compose exec web python manage.py check. Verify Django can execute SELECT 1 on PostgreSQL and /admin/login/ returns HTTP 200. If blocked report exact redacted error, don't switch databases. Report files changed and actual pass/fail for each check. Stop.
~~~

## 2 — Models and admin

~~~text
Work only in the project root (D:\Projects\Paediatric OT Clinic Management System). Keep the three original demo files unchanged. Do only task 2. Inspect backend settings and read the keys plus one example per list in clinic.json using a small read-only command. Don't dump all records or secrets. Use Docker Compose web for Django commands.

Create one Django app clinic. Implement Site, Room, Therapist (optional one-to-one auth user), Client (nullable assigned therapist), Guardian, ClientGuardian through model, Appointment and WaitlistEntry. Map every input field, using stable unique source codes for demo IDs and real foreign keys. Support shared guardians, unique client/guardian pairs and at most one primary guardian per child. Add database checks for appointment end after start, valid ISO weekday and 0 <= from_hour < to_hour <= 24, positive minutes. Include statuses in sample data plus Scheduled for appointments and Booked for waitlist. Use timezone-aware datetimes. Register all models in admin with useful list columns, search and filters. No importer, API or other features yet.

Create and apply migrations. Run manage.py check and makemigrations --check --dry-run. Add and run Django TestCase tests for shared guardians, duplicate links, duplicate primary guardians and invalid ranges. Report actual results and changed files. No commits or database resets. Stop.
~~~

## 3 — Import synthetic data

~~~text
Only work in the project root (D:\Projects\Paediatric OT Clinic Management System). Inspect the actual models and clinic.json structure first. Keep original files unchanged. Implement python manage.py seed_demo in clinic, local development only. Read /app/clinic.json by default (allow --path for tests). Use one atomic transaction. Import site, room and therapist from top-level strings, then clients, guardians, relationships, appointments and waitlist. Preserve codes, shared guardians, nullable therapist, ISO timestamps and statuses. Use stable unique identifiers and client/guardian pairs. Skip identical records, report conflicts rather than overwriting manual edits. Validate references, reject malformed data and roll back on failure. Never flush tables or create passwords. No API or UI.

Add Django tests for running twice, missing references with rollback and an existing edited record. Run tests, then run seed_demo twice in Docker Compose web and query actual counts. Expect 1 site, 1 room, 1 therapist, 40 clients (30 active), 40 guardians, 41 links, 30 appointments (12 Completed, 16 Confirmed, 1 Cancelled, 1 NoShow) and 10 waitlist entries (9 Waiting, 1 Paused). Check C01 has G01 and G41 and C02 shares G01. Verify A18 starts at 16:00 Sydney time on 5 May 2027. Update README with commands including interactive createsuperuser for the human user. Never ask for a password in chat. Report actual outputs and stop.
~~~
