#!/usr/bin/env bash
# Render build step: install dependencies and collect static files.
# No database work here: on paid plans the build can't reach the private
# network the database lives on. That happens in predeploy.sh instead.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
