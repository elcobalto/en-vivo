"""Finding on MusicBrainz the album each song came from: one song (setlist and admin pages), or as many as fit in
a few seconds for the scheduled GitHub Action (``/cron/albums/``), so nobody has to keep a page open.

The Action calls again and again, sending back the ``before`` it got: songs go newest first, so the day's import
is done before any backlog, and a song MusicBrainz can't answer is passed over until the next day's run.
"""
from __future__ import annotations

import logging
import time

from django.core.cache import cache
from django.utils import timezone

from .albums import remember_album
from .models import Song

logger = logging.getLogger(__name__)

STEP_SECONDS = 15  # a lookup can take some 8 s more, and the server cuts requests at 30 s
MAX_FAILURES = 3  # in a row: MusicBrainz is down, so stop asking


def look_up(song: Song) -> bool:
    """Look the song up and save the answer, even if it's "no album". False if MusicBrainz is busy or unreachable:
    the song stays unchecked, to be tried again later."""
    from .musicbrainz import song_album

    # MusicBrainz allows about one request per second from us, across all visitors.
    wait = (cache.get("mb-last-call") or 0) + 1.1 - time.time()
    if wait > 0:
        time.sleep(min(wait, 2))
    cache.set("mb-last-call", time.time(), 10)
    try:
        # A cover is found on the original artist's albums (a Beatles song on a Beatles album).
        if song.cover_of_name:
            found = song_album(song.title, song.cover_of_name, "")
        else:
            found = song_album(song.title, song.artist.name, song.artist.mbid or "")
    except Exception as e:
        logger.warning("Album lookup for song %s failed: %r", song.pk, e)
        return False
    if found:
        song.album_title, song.album_year, song.album_mbid = found["title"][:240], found["year"], found["mbid"]
    song.album_checked_at = timezone.now()
    song.save(update_fields=["album_title", "album_year", "album_mbid", "album_checked_at"])
    remember_album(song)
    return True


def run(before: int | None = None, seconds: float = STEP_SECONDS) -> dict:
    """Look up songs for about ``seconds``, newest first, starting below the song id ``before``.

    "status" is "running" (call again with the new "before"), "done" or "unavailable" (MusicBrainz isn't answering).
    """
    deadline = time.monotonic() + seconds
    checked = found = failed = in_a_row = 0
    status = "running"
    while True:
        songs = Song.objects.filter(album_checked_at=None).select_related("artist").order_by("-pk")
        song = (songs if before is None else songs.filter(pk__lt=before)).first()
        if song is None:
            status = "done"
            break
        if in_a_row >= MAX_FAILURES:
            status = "unavailable"
            break
        if time.monotonic() >= deadline:
            if failed and not checked:  # slow failures: the time ran out before MAX_FAILURES
                status = "unavailable"
            break
        before = song.pk
        if look_up(song):
            checked, in_a_row = checked + 1, 0
            found += bool(song.album_title)
        else:
            failed, in_a_row = failed + 1, in_a_row + 1
    return {"status": status, "before": before, "checked": checked, "found": found, "failed": failed,
            "pending": Song.objects.filter(album_checked_at=None).count()}
