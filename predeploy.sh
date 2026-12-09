#!/usr/bin/env bash
# Render pre-deploy step: runs after the build, before the new version goes
# live, with access to the database. A failure here cancels the deploy.
set -o errexit

python manage.py migrate --no-input
python manage.py createcachetable

# Best effort: fill artist countries from MusicBrainz (never fails the deploy).
python manage.py fill_artist_countries --limit 100 || true
