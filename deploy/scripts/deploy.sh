#!/usr/bin/env bash
#
# deploy/scripts/deploy.sh
#
# Deploys the latest code for the Rayy CRM Reporting Service:
# pulls latest git, installs requirements, runs migrations, collects static
# files, installs the systemd unit files and nginx config from this repo,
# and restarts all services.
#
# Does NOT modify the systemd/nginx file contents themselves — it only
# copies whatever is currently checked into deploy/systemd/ and
# deploy/nginx/ in this repository, exactly as-is.

set -euo pipefail

# --- Configuration (adjust to match your actual server layout) ---
APP_DIR="${APP_DIR:-/var/www/Rayy_CRM_report}"
VENV_DIR="${VENV_DIR:-$APP_DIR/.venv}"
NGINX_SITE_NAME="${NGINX_SITE_NAME:-rayder.in.conf}"

DJANGO_SERVICE="rayy-crm-report"
CELERY_SERVICE="rayy-crm-celery"
CELERY_BEAT_SERVICE="rayy-crm-celery-beat"

echo "=================================================================="
echo " Rayy CRM Reporting Service — deploy"
echo " APP_DIR: $APP_DIR"
echo "=================================================================="

if [[ $EUID -ne 0 ]]; then
  echo "This script must be run as root (or with sudo)." >&2
  exit 1
fi

cd "$APP_DIR"

echo "--> [1/10] Pulling latest code from git..."
git pull

echo "--> [2/10] Activating virtual environment and installing requirements..."
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
pip install -r requirements.txt

echo "--> [3/10] Running database migrations..."
python manage.py migrate

echo "--> [4/10] Collecting static files..."
python manage.py collectstatic --noinput

deactivate

echo "--> [5/10] Installing systemd unit files from deploy/systemd/ ..."
if compgen -G "$APP_DIR/deploy/systemd/*.service" > /dev/null; then
  cp "$APP_DIR"/deploy/systemd/*.service /etc/systemd/system/
else
  echo "    WARNING: no *.service files found in deploy/systemd/ — skipping." >&2
fi

echo "--> [6/10] Installing nginx site config from deploy/nginx/$NGINX_SITE_NAME ..."
if [[ -f "$APP_DIR/deploy/nginx/$NGINX_SITE_NAME" ]]; then
  cp "$APP_DIR/deploy/nginx/$NGINX_SITE_NAME" "/etc/nginx/sites-available/$NGINX_SITE_NAME"
  if [[ ! -L "/etc/nginx/sites-enabled/$NGINX_SITE_NAME" ]]; then
    ln -s "/etc/nginx/sites-available/$NGINX_SITE_NAME" "/etc/nginx/sites-enabled/$NGINX_SITE_NAME"
    echo "    Created symlink in sites-enabled/."
  else
    echo "    Symlink already present in sites-enabled/."
  fi
else
  echo "    WARNING: $APP_DIR/deploy/nginx/$NGINX_SITE_NAME not found — skipping nginx config install." >&2
fi

echo "--> [7/10] Reloading systemd unit files..."
systemctl daemon-reload

echo "--> [8/10] Enabling services to start on boot..."
systemctl enable "$DJANGO_SERVICE"
systemctl enable "$CELERY_SERVICE"
systemctl enable "$CELERY_BEAT_SERVICE"

echo "--> [9/10] Restarting services..."
systemctl restart "$DJANGO_SERVICE"
systemctl restart "$CELERY_SERVICE"
systemctl restart "$CELERY_BEAT_SERVICE"

echo "--> [10/10] Validating and reloading nginx..."
nginx -t
systemctl reload nginx

echo "=================================================================="
echo " Deploy complete."
echo "=================================================================="
echo " Service status:"
systemctl --no-pager status "$DJANGO_SERVICE" | head -n 5
echo "------------------------------------------------------------------"
systemctl --no-pager status "$CELERY_SERVICE" | head -n 5
echo "------------------------------------------------------------------"
systemctl --no-pager status "$CELERY_BEAT_SERVICE" | head -n 5
echo "=================================================================="
echo " Current git commit: $(git rev-parse --short HEAD)"
echo " Check logs with:"
echo "   journalctl -u $DJANGO_SERVICE -f"
echo "   journalctl -u $CELERY_SERVICE -f"
echo "   journalctl -u $CELERY_BEAT_SERVICE -f"
echo "=================================================================="
