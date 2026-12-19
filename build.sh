#!/usr/bin/env bash
set -euo pipefail
python -m pip install -r requirements.txt
python manage.py collectstatic --noinput
# One controlled deployment action (not in Gunicorn workers).
if [[ "${RENDER:-false}" == "true" ]]; then
    python manage.py migrate --noinput
    python manage.py seed_demo
    python manage.py check --deploy
fi
