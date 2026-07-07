#!/usr/bin/env bash
#
# deploy/scripts/install.sh
#
# Fresh VPS setup for the Rayy CRM Reporting Service.
# Installs system packages, Python, Nginx, Redis, Git, creates the
# virtualenv, and installs Python requirements.
#
# Does NOT start, enable, or configure any service — that is deploy.sh's job.
# Safe to re-run (idempotent apt/pip operations).

set -euo pipefail

# --- Configuration (adjust to match your actual server layout) ---
APP_DIR="${APP_DIR:-/var/www/Rayy_CRM_report}"
VENV_DIR="${VENV_DIR:-$APP_DIR/.venv}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "=================================================================="
echo " Rayy CRM Reporting Service — fresh server install"
echo " APP_DIR:  $APP_DIR"
echo " VENV_DIR: $VENV_DIR"
echo "=================================================================="

if [[ $EUID -ne 0 ]]; then
  echo "This script must be run as root (or with sudo)." >&2
  exit 1
fi

echo "--> Updating apt package index..."
apt-get update -y

echo "--> Installing system packages (python3, venv, pip, build tools, git, nginx, redis, postgresql client)..."
apt-get install -y \
  python3 \
  python3-venv \
  python3-pip \
  python3-dev \
  build-essential \
  libpq-dev \
  git \
  nginx \
  redis-server \
  postgresql-client

echo "--> Verifying Python version..."
"$PYTHON_BIN" --version

if [[ ! -d "$APP_DIR" ]]; then
  echo "ERROR: $APP_DIR does not exist. Clone the repository there first, e.g.:" >&2
  echo "  git clone <your-repo-url> $APP_DIR" >&2
  exit 1
fi

cd "$APP_DIR"

echo "--> Creating virtual environment at $VENV_DIR (if not already present)..."
if [[ ! -d "$VENV_DIR" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
else
  echo "    Virtual environment already exists, skipping creation."
fi

echo "--> Upgrading pip inside the virtual environment..."
"$VENV_DIR/bin/pip" install --upgrade pip

echo "--> Installing Python requirements from requirements.txt..."
"$VENV_DIR/bin/pip" install -r requirements.txt

echo "--> Installing gunicorn (production WSGI server, per docs/deployment_guide.md)..."
"$VENV_DIR/bin/pip" install gunicorn

echo "=================================================================="
echo " Install complete. No services were started or enabled."
echo " Next steps:"
echo "   1. Create $APP_DIR/.env with real production values."
echo "   2. Run deploy/scripts/deploy.sh to install/enable/start services."
echo "=================================================================="
