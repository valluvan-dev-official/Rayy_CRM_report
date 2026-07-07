# Deployment Guide

> Docker packaging is intentionally out of scope for this pass — the service
> is currently run directly via `python manage.py runserver` (dev) or a WSGI
> server (prod). Docker/Compose can be added later without any code changes,
> since configuration is already fully environment-driven (12-factor).

## Prerequisites

- Python 3.12+ (project targets 3.13-compatible code; tested on 3.12)
- PostgreSQL 14+
- Redis 6+

## Local development

```bash
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash; use .venv\Scripts\activate.bat on cmd
pip install -r requirements.txt

cp .env.example .env
# Edit .env: set DJANGO_SECRET_KEY, FIELD_ENCRYPTION_KEY, POSTGRES_*, ZOHO_* (see docs/zoho_oauth_guide.md)

python manage.py migrate
python manage.py createsuperuser   # optional, for /admin/

python manage.py runserver
```

Service is now at `http://127.0.0.1:8000/`. Swagger UI:
`http://127.0.0.1:8000/api/schema/swagger-ui/`.

At this point `/api/reports/*` will return empty lists — the warehouse tables
are only populated by the sync engine. Follow `docs/zoho_oauth_guide.md` to
seed OAuth credentials, then `docs/sync_engine_guide.md` to run an initial
full sync for each module.

### Running Celery (background jobs — now required, not just cache-warming)

Celery worker + beat now do more than warm caches: they **are** the ETL
pipeline that keeps the warehouse fresh (incremental sync every 5 minutes for
leads/contacts/deals, hourly metadata, daily/weekly/monthly validation — see
`docs/sync_engine_guide.md`). In separate terminals, with the same `.env` /
venv:

```bash
celery -A reporting_service worker --loglevel=info
celery -A reporting_service beat --loglevel=info
```

`django-celery-beat` schedules are stored in the database
(`DatabaseScheduler`); the `CELERY_BEAT_SCHEDULE` in
`reporting_service/settings/base.py` seeds sensible defaults for token
refresh, warehouse sync, metadata sync, and cache/history cleanup.

## Running tests

```bash
pip install -r requirements.txt
pytest
```

Tests run against an in-memory SQLite database
(`reporting_service/settings/test.py`) and an in-memory cache — no external
Postgres/Redis server is required to run the suite.

## Production settings

Use `DJANGO_SETTINGS_MODULE=reporting_service.settings.production`, which
layers on top of `base.py`:

- `DEBUG=False`
- HTTPS redirect, HSTS, secure cookies enabled
- All secrets still sourced from environment variables — nothing hardcoded

Run behind a production WSGI server, e.g.:

```bash
pip install gunicorn
DJANGO_SETTINGS_MODULE=reporting_service.settings.production \
  gunicorn reporting_service.wsgi:application --bind 0.0.0.0:8000 --workers 4
```

Put a reverse proxy (nginx, an API gateway, or a cloud load balancer) in
front for TLS termination.

## Environment variables

See `.env.example` for the full, documented list. Never commit `.env` — only
`.env.example` (with placeholder values) is version-controlled.

## Health/readiness endpoints (for process managers / load balancers)

- `GET /api/health` — liveness (process up)
- `GET /api/health/ready` — readiness (DB + cache reachable)
- `GET /api/metrics` — cache hit ratio, OAuth refresh stats
- `GET /api/sync-dashboard` (`X-Admin-API-Key`) — sync health, last/next sync
  per module, Celery queue size, failed-sync count (see
  `docs/sync_engine_guide.md`)

## Future: Docker

When Docker packaging is picked back up, the natural shape is:

- `web` service: gunicorn + this Django app
- `worker` service: `celery -A reporting_service worker`
- `beat` service: `celery -A reporting_service beat`
- `db`: postgres:16
- `redis`: redis:7

No application code changes are required for this — settings are already
fully environment-variable driven.
