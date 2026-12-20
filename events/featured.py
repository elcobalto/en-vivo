"""Featured artists: the home page's default view.

An artist is featured when an admin picked them (``Artist.featured``), or when enough different people
(``SiteSettings.featured_min_people``) want to go to one of their upcoming shows or went to one of their shows.
"""
from __future__ import annotations

from collections import Counter

from django.db.models import Q
from django.utils import timezone

from .models import Event, Log, SiteSettings, WantToGo


def popular_artist_ids(min_people: int | None = None) -> set[int]:
    """Artists that at least ``min_people`` different people want to see (upcoming) or saw."""
    if min_people is None:
        min_people = SiteSettings.load().featured_min_people
    today = timezone.localdate()
    wanted = (WantToGo.objects.filter(event__date__gte=today, event__artists__isnull=False)
              .order_by().values_list("event__artists", "user"))
    went = Log.objects.filter(event__artists__isnull=False).order_by().values_list("event__artists", "user")
    # UNION drops repeats, so someone counts once per artist however many of their shows they went to.
    people = Counter(artist for artist, _user in wanted.union(went))
    return {artist for artist, n in people.items() if n >= min_people}


def featured_events():
    """The pks of shows with a featured artist (a subquery, for ``pk__in``)."""
    return Event.objects.filter(Q(artists__featured=True) | Q(artists__in=popular_artist_ids())).values("pk")
