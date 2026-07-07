# Deployment Guide — Rayy CRM Reporting Service

This directory (`deploy/`) holds this project's Infrastructure as Code:
systemd unit files, the nginx site config, and the shell scripts used to
install and deploy the service on a production VPS.

> **Status note:** `deploy/systemd/*.service` and
> `deploy/nginx/rayder.in.conf` are placeholders for the exact files
> currently running on the production server — they have not yet been
> added to this repository. Add them exactly as they exist on the server
> before running `deploy/scripts/deploy.sh` for the first time (see
> "Copy service files" / "Copy nginx config" below).

---

## 1. Server preparation

Provision a VPS (Ubuntu/Debian assumed below) with root/sudo access, then
run the install script to set up system dependencies, Python, Nginx,
Redis, and the virtual environment:

```bash
sudo APP_DIR=/var/www/Rayy_CRM_report deploy/scripts/install.sh
```

`install.sh` does **not** start any service — it only prepares the machine
(packages, Python venv, `pip install -r requirements.txt`). Adjust
`APP_DIR` if your repo lives somewhere other than `/var/www/Rayy_CRM_report`.

You'll also need a running PostgreSQL server reachable from this VPS
(either installed locally or a managed instance) — `install.sh` installs
only the `postgresql-client` package, not the PostgreSQL server itself.

## 2. Clone the repository

```bash
sudo mkdir -p /var/www/Rayy_CRM_report
sudo chown "$USER":"$USER" /var/www/Rayy_CRM_report
git clone <your-repo-url> /var/www/Rayy_CRM_report
cd /var/www/Rayy_CRM_report
```

Then run `install.sh` as shown in step 1 (it expects the repo to already
be cloned at `APP_DIR`).

## 3. Environment (`.env`)

Copy the template and fill in real production values:

```bash
cp .env.example .env
nano .env
```

At minimum, set for production:

```
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=rayder.in,www.rayder.in
DJANGO_SETTINGS_MODULE=reporting_service.settings.production
DJANGO_SECRET_KEY=<generate: python -c "import secrets; print(secrets.token_urlsafe(50))">
FIELD_ENCRYPTION_KEY=<generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
POSTGRES_DB=...
POSTGRES_USER=...
POSTGRES_PASSWORD=...
POSTGRES_HOST=...
POSTGRES_PORT=5432
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2
ZOHO_DC=IN
ZOHO_CLIENT_ID=...
ZOHO_CLIENT_SECRET=...
ZOHO_API_VERSION=v8
REPORTING_API_KEYS=...
ADMIN_API_KEYS=...
```

See `.env.example` for the complete, documented list. **Never commit the
real `.env` file** — it's already excluded via `.gitignore`.

## 4. Database

Ensure the PostgreSQL database and user referenced in `.env` exist and are
reachable from this server before continuing:

```bash
psql -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\dt'
```

## 5. Migrations

```bash
source /var/www/Rayy_CRM_report/.venv/bin/activate
python manage.py migrate
```

Then seed the Zoho OAuth credential (see `docs/zoho_oauth_guide.md` in the
project root for the full procedure) if this is a fresh database:

```bash
python manage.py shell
```
```python
from accounts_app.models import OAuthCredential
OAuthCredential.objects.update_or_create(
    provider="zoho",
    defaults={
        "client_id": "<ZOHO_CLIENT_ID>",
        "client_secret": "<ZOHO_CLIENT_SECRET>",
        "refresh_token": "<REFRESH_TOKEN>",
        "dc_region": "IN",
        "is_active": True,
    },
)
```

## 6. Collectstatic

```bash
python manage.py collectstatic --noinput
deactivate
```

## 7. Copy service files

The systemd unit files for this project live in `deploy/systemd/` in this
repository. Once they've been added (see the status note at the top of
this file), install them:

```bash
sudo cp deploy/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
```

Services expected:

| Unit file | Purpose |
|---|---|
| `rayy-crm-report.service` | Django app (gunicorn) |
| `rayy-crm-celery.service` | Celery worker (sync engine background jobs) |
| `rayy-crm-celery-beat.service` | Celery beat (scheduled incremental sync, metadata sync, data-quality checks) |

## 8. Copy nginx config

```bash
sudo cp deploy/nginx/rayder.in.conf /etc/nginx/sites-available/rayder.in.conf
sudo ln -s /etc/nginx/sites-available/rayder.in.conf /etc/nginx/sites-enabled/rayder.in.conf
sudo nginx -t
sudo systemctl reload nginx
```

## 9. Enable services

```bash
sudo systemctl enable rayy-crm-report
sudo systemctl enable rayy-crm-celery
sudo systemctl enable rayy-crm-celery-beat
```

## 10. Restart services

```bash
sudo systemctl restart rayy-crm-report
sudo systemctl restart rayy-crm-celery
sudo systemctl restart rayy-crm-celery-beat
```

Steps 5–10 above are exactly what `deploy/scripts/deploy.sh` automates for
subsequent deploys — after the very first manual setup, day-to-day
deploys are just:

```bash
sudo deploy/scripts/deploy.sh
```

## 11. SSL / Certbot

Once nginx is serving the site over plain HTTP and DNS for `rayder.in`
points at this server:

```bash
sudo apt-get install -y certbot python3-certbot-nginx
sudo certbot --nginx -d rayder.in -d www.rayder.in
```

Certbot will edit the nginx config to add the SSL server block and set up
auto-renewal via a systemd timer (`certbot.timer`, installed by the
`certbot` package). Verify renewal works with a dry run:

```bash
sudo certbot renew --dry-run
```

## 12. Power BI

Once the service is live and reachable over HTTPS, point Power BI at:

```
https://rayder.in/api/reports/leads
```

with the `X-API-Key` header set to a value from `REPORTING_API_KEYS` in
`.env`. Full instructions (including scheduled refresh setup in the Power
BI Service) are in `docs/powerbi_integration_guide.md` at the project root
— nothing about that guide changes based on how the service is deployed.

## 13. Troubleshooting

**Service won't start:**
```bash
sudo systemctl status rayy-crm-report
sudo journalctl -u rayy-crm-report -n 100 --no-pager
```

**Celery not processing jobs:**
```bash
sudo systemctl status rayy-crm-celery
sudo journalctl -u rayy-crm-celery -n 100 --no-pager
```

**Celery beat not scheduling:**
```bash
sudo systemctl status rayy-crm-celery-beat
sudo journalctl -u rayy-crm-celery-beat -n 100 --no-pager
```

**Nginx config errors:**
```bash
sudo nginx -t
```

**Database connection errors:** confirm `.env`'s `POSTGRES_*` values and
that the DB is reachable from this server (`psql -h ... -U ... -d ...`).

**"401 Unauthorized" on `/api/reports/*`:** confirm `REPORTING_API_KEYS`
is set in `.env` and the request sends a matching `X-API-Key` header.

**"OAuth reauth required" errors:** the Zoho refresh token needs
re-authorization — see `docs/zoho_oauth_guide.md`.

## 14. Verification commands

After a deploy, confirm the service is healthy:

```bash
# Process-level
systemctl is-active rayy-crm-report rayy-crm-celery rayy-crm-celery-beat
nginx -t

# Application-level
curl -s https://rayder.in/api/health
curl -s https://rayder.in/api/health/ready

# Sync engine
curl -s -H "X-Admin-API-Key: <your admin key>" https://rayder.in/api/admin/sync/status
curl -s -H "X-Admin-API-Key: <your admin key>" https://rayder.in/api/sync-dashboard

# Reporting API
curl -s -H "X-API-Key: <your reporting key>" https://rayder.in/api/reports/leads
```

`/api/health` and `/api/health/ready` should both return `200`. The sync
status/dashboard endpoints should show recent, successful `SyncExecution`
entries once Celery beat has run for a few cycles.

---

## Rollback

If a deploy causes a problem:

```bash
sudo deploy/scripts/rollback.sh
```

This moves the working tree back one commit, reinstalls requirements,
re-runs migrations, and restarts all three services. It only ever steps
back one commit — run it again to go back further, or run
`deploy/scripts/deploy.sh` (after `git pull`) to move forward again.
