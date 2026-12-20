"""Featured shows: the home page's default view.

A show is featured when an admin picked it (``Event.featured``), or when enough different people
(``SiteSettings.featured_min_people``) logged it or want to go to it (while it's upcoming).
"""
from __future__ import annotations

from collections import Counter

from django.db.models import Q
from django.utils import timezone

from .models import Event, Log, SiteSettings, WantToGo


def popular_event_ids(min_people: int | None = None) -> set[int]:
    """Shows that at least ``min_people`` different people logged, or want to go to (upcoming)."""
    if min_people is None:
        min_people = SiteSettings.load().featured_min_people
    today = timezone.localdate()
    wanted = WantToGo.objects.filter(event__date__gte=today).order_by().values_list("event", "user")
    went = Log.objects.order_by().values_list("event", "user")
    # UNION drops repeats: someone who logged a show and also wants to go to it counts once.
    people = Counter(event for event, _user in wanted.union(went))
    return {event for event, n in people.items() if n >= min_people}


def featured_events():
    """The pks of featured shows (a subquery, for ``pk__in``)."""
    return Event.objects.filter(Q(featured=True) | Q(pk__in=popular_event_ids())).values("pk")
