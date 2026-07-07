#!/usr/bin/env bash
#
# deploy/scripts/rollback.sh
#
# Rolls back the Rayy CRM Reporting Service to the previous Git commit and
# restarts services. Does not touch systemd/nginx config files themselves —
# only moves the working tree back one commit and restarts what's already
# installed.

set -euo pipefail

APP_DIR="${APP_DIR:-/var/www/Rayy_CRM_report}"
VENV_DIR="${VENV_DIR:-$APP_DIR/.venv}"

DJANGO_SERVICE="rayy-crm-report"
CELERY_SERVICE="rayy-crm-celery"
CELERY_BEAT_SERVICE="rayy-crm-celery-beat"

echo "=================================================================="
echo " Rayy CRM Reporting Service — rollback"
echo " APP_DIR: $APP_DIR"
echo "=================================================================="

if [[ $EUID -ne 0 ]]; then
  echo "This script must be run as root (or with sudo)." >&2
  exit 1
fi

cd "$APP_DIR"

CURRENT_COMMIT="$(git rev-parse --short HEAD)"
echo "--> Current commit: $CURRENT_COMMIT"

echo "--> Rolling back to previous commit (HEAD~1)..."
git reset --hard HEAD~1

NEW_COMMIT="$(git rev-parse --short HEAD)"
echo "--> Now at commit: $NEW_COMMIT"

echo "--> Installing requirements for the rolled-back commit..."
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
pip install -r requirements.txt

echo "--> Running migrations (in case the previous commit needs a downgrade-safe re-apply)..."
python manage.py migrate

echo "--> Collecting static files..."
python manage.py collectstatic --noinput

deactivate

echo "--> Restarting services..."
systemctl restart "$DJANGO_SERVICE"
systemctl restart "$CELERY_SERVICE"
systemctl restart "$CELERY_BEAT_SERVICE"

echo "=================================================================="
echo " Rollback complete: $CURRENT_COMMIT -> $NEW_COMMIT"
echo "=================================================================="
echo " Service status:"
systemctl --no-pager status "$DJANGO_SERVICE" | head -n 5
echo "------------------------------------------------------------------"
systemctl --no-pager status "$CELERY_SERVICE" | head -n 5
echo "------------------------------------------------------------------"
systemctl --no-pager status "$CELERY_BEAT_SERVICE" | head -n 5
echo "=================================================================="
echo " If this rollback is wrong, re-run 'git pull' via deploy.sh to move"
echo " forward again — rollback.sh only ever steps back ONE commit at a time."
echo "=================================================================="
