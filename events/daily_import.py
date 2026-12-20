"""The daily import of a country's new setlist.fm setlists (Chile), asked for by a scheduled GitHub Action.

Each day gets one country import (an ``ArtistImport`` with no artist and no one who started it) covering the
last ``DAILY_IMPORT_DAYS`` days, since setlists are often added days after the show; ones already imported are
just counted. The Action calls ``/cron/daily-import/`` again and again, each call doing ``run`` for about
15 seconds (the server cuts requests at 30 s), until the import is done or paused (out of today's budget).
"""
from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django_countries import countries

from . import artist_import as importer
from .models import ArtistImport

STEP_SECONDS = 15


def todays_job() -> ArtistImport:
    """Today's import: the unfinished one, or a new one (a finished one stays, so a second run does nothing)."""
    country = settings.DAILY_IMPORT_COUNTRY
    since = timezone.localdate() - timedelta(days=settings.DAILY_IMPORT_DAYS)
    job = (ArtistImport.objects.filter(artist_mbid="", country=country, state="", city="", since_date=since,
                                       started_by=None).order_by("-pk").first())
    if job:
        return job
    return ArtistImport.objects.create(
        artist_name=f"{countries.name(country)} (daily)", artist_mbid="", country=country, since_date=since,
        started_by=None, look_up_venues=True,
    )


def run(seconds: float = STEP_SECONDS) -> ArtistImport:
    job = todays_job()
    if job.status == ArtistImport.Status.PAUSED:  # out of budget on an earlier run (or paused by an admin): retry
        job.status = ArtistImport.Status.RUNNING
        job.save(update_fields=["status", "updated_at"])
    if job.status == ArtistImport.Status.RUNNING:
        importer.run_step(job, seconds)
    return job
