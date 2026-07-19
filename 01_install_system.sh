#!/usr/bin/env bash
# Steven — Phase 1: System Setup
# Run on the Pi as user `admin`: bash 01_install_system.sh
set -euo pipefail

BASE=/home/admin/steven

echo "== Installing system packages =="
sudo apt update
sudo apt install -y python3-venv python3-pip libasound2-dev alsa-utils

echo "== Creating directory structure =="
mkdir -p "$BASE"/{models,sounds,logs}
cd "$BASE"

# Copy requirements.txt, config.yaml, .env.template, steven.service into $BASE
# before running this, or re-run from within $BASE.
if [ ! -f requirements.txt ]; then
  echo "requirements.txt not found in $BASE — copy it here first." >&2
  exit 1
fi

echo "== Creating Python venv =="
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "== Setting .env permissions (if present) =="
[ -f .env ] && chmod 600 .env

echo
echo "Done. Structure at $BASE:"
ls -la "$BASE"
echo
echo "Activate venv later with: source $BASE/venv/bin/activate"
