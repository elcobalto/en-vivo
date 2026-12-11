from __future__ import annotations

from django import forms
from django.conf import settings
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import formats
from django.utils.translation import gettext, gettext_lazy as _, ngettext
from django_countries import countries

from .models import (
    CREDIT_ROLES,
    PLAY_TYPES,
    allowed_roles,
    ActLog,
    Comment,
    Event,
    EventType,
    EventList,
    EventArtist,
    FavoriteEvent,
    Feedback,
    Log,
    Artist,
    Play,
    Production,
    Profile,
    Staging,
    Venue,
)
from .templatetags.event_extras import stars


class BootstrapMixin:
    """Adds Bootstrap classes to default Django widgets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class EventForm(BootstrapMixin, forms.ModelForm):
    photo_for_all_days = forms.BooleanField(required=False)
    photo_for_staging = forms.BooleanField(required=False)
    new_venue_name = forms.CharField(label=_("New venue name"), max_length=200, required=False)
    new_venue_city = forms.CharField(label=_("City"), max_length=120, required=False)
    new_venue_country = forms.ChoiceField(
        # A callable, so country names follow the language of each page.
        label=_("Country"), required=False, choices=lambda: [("", "—")] + list(countries)
    )

    class Meta:
        model = Event
        fields = [
            "title",
            "event_type",
            "date",
            "venue",
            "play",
            "staging",
            "production",
            "description",
            "image_url",
            "image_display",
            "lineup_by_time",
            "headliners_first",
        ]
        widgets = {
            "venue": forms.HiddenInput(attrs={"class": "vs-value"}),
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "description": forms.Textarea(attrs={"rows": 4}),
        }
        labels = {"title": _("Title"), "event_type": _("Type"), "date": _("Date"), "venue": _("Venue"),
                  "description": _("Description"), "image_url": _("Poster / image URL")}
        help_texts = {"play": _("Only for theater and dance: the original play this staging is of. Its name becomes the event's name."),
                      "staging": _("Which production of the play this date belongs to (the West End, Broadway, a "
                                   "season in Santiago…). Its dates share the staging's photo."),
                      "production": _("Only for festivals: the festival this day belongs to. Tours are set per act in the lineup.")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["production"].queryset = Production.objects.filter(event_type=EventType.FESTIVAL)
        self.fields["production"].label = _("Festival")
        self.fields["image_display"].required = False
        from .merge import photo_siblings

        self._setup_staging()
        siblings = None if self.instance.staging_id else photo_siblings(self.instance)
        if siblings:
            self.fields["photo_for_all_days"].label = gettext("Use this photo for %(what)s (%(others)s)") % {
                "what": siblings["label"], "others": siblings["others"]}
            # On by default, unless one of them has a different photo of its own: then saving other edits
            # shouldn't replace it (ticking the box still does).
            self.fields["photo_for_all_days"].initial = not siblings["own_photos"]
            if siblings["own_photos"]:
                n = siblings["own_photos"]
                self.fields["photo_for_all_days"].help_text = ngettext(
                    "Off because %(n)s of them has a different photo; tick it to replace it.",
                    "Off because %(n)s of them have a different photo; tick it to replace them.", n) % {"n": n}
        else:
            del self.fields["photo_for_all_days"]
        extras = ("photo_for_all_days", "photo_for_staging")
        order = [n for n in self.fields if n not in extras]
        for name in reversed(extras):
            if name in self.fields:
                order.insert(order.index("image_url") + 1, name)
        self.order_fields(order)
        self.fields["title"].required = False
        placeholder = gettext("Leave blank to use the headliner's name")
        if self.instance.pk and self.instance.title_is_auto:
            # Keep generated titles blank in the form so they keep following lineup/venue/date.
            self.initial["title"] = ""
            placeholder = gettext("Automatic: %(title)s") % {"title": self.instance.title}
        self.fields["title"].widget.attrs["placeholder"] = placeholder

    def _setup_staging(self) -> None:
        """The Staging choice lists the stagings of the event's play (only shown when there's a play); the
        "whole staging" photo box shows on dates that belong to one."""
        instance = self.instance
        staging = instance.staging if instance.staging_id else None
        initial_staging = self.initial.get("staging")
        initial_staging = initial_staging if isinstance(initial_staging, Staging) else None  # (an id when editing)
        initial_play = self.initial.get("play")
        initial_play = initial_play if isinstance(initial_play, Play) else None
        play = instance.play if instance.play_id else (initial_play or
                                                        (initial_staging.play if initial_staging else None))
        sent = self.data.get(self.add_prefix("play")) if self.is_bound else None
        if sent and str(sent).isdigit():
            play = Play.objects.filter(pk=sent).first() or play
        if play:
            field = self.fields["staging"]
            field.queryset = Staging.objects.filter(play=play).select_related("play")
            field.empty_label = gettext("New staging")
            field.label_from_instance = lambda s: s.title or s.where_and_when or s.name  # the play is chosen above
        else:
            del self.fields["staging"]
        if staging:
            n = staging.dates.count()
            self.fields["photo_for_staging"].label = ngettext(
                "Use this photo for the whole staging (%(n)s date)",
                "Use this photo for the whole staging (%(n)s dates)", n) % {"n": n}
            self.fields["photo_for_staging"].help_text = gettext(
                "Dates without a photo of their own show the staging's. Untick it to keep this photo for this date only.")
            self.fields["photo_for_staging"].initial = not staging.image_url
            self.fields["image_url"].help_text = gettext("Leave blank to show the staging's photo.")
        else:
            del self.fields["photo_for_staging"]

    def clean_title(self) -> str:
        title = (self.cleaned_data.get("title") or "").strip()
        self.instance.title_is_auto = not title
        return title

    def clean_image_display(self) -> str:
        return self.cleaned_data.get("image_display") or Event.Thumbnail.FIT

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("venue") and (cleaned.get("new_venue_name") or "").strip():
            self.add_error("new_venue_name", gettext("Pick an existing venue or add a new one, not both."))
        # The original play is for theater and dance, the festival field for festivals (hidden for other types).
        event_type = cleaned.get("event_type")
        if event_type not in PLAY_TYPES:
            cleaned["play"] = None
        staging = cleaned.get("staging")
        if staging and staging.pk != self.instance.staging_id and staging.play_id != getattr(cleaned.get("play"), "pk", None):
            cleaned["staging"] = None  # a staging of another play: the date gets one of its own play
        if event_type != EventType.FESTIVAL:
            cleaned["production"] = None
        # City/country only matter when a new venue name is typed (they may be pre-filled from the profile).
        return cleaned

    def selected_venue(self) -> Venue | None:
        """The venue currently chosen (also after a failed submit), for the search box label."""
        value = self["venue"].value()
        if not value:
            return None
        return Venue.objects.filter(pk=value).first() if str(value).isdigit() else None

    def create_new_venue(self) -> Venue | None:
        """Create the venue typed into the 'new venue' fields (call before save, inside a transaction)."""
        name = (self.cleaned_data.get("new_venue_name") or "").strip()
        if not name:
            return None
        from .places import standard_city

        country = (self.cleaned_data.get("new_venue_country") or "").strip().upper()
        city = (self.cleaned_data.get("new_venue_city") or "").strip()
        venue = Venue.objects.filter(name__iexact=name, city__iexact=standard_city(country, city)).first() \
            or Venue.objects.create(name=name, city=city, country=country)
        self.instance.venue = venue
        return venue


class LazySelect(forms.Select):
    """A select that renders only the empty choice and the current value.

    Lineup rows would otherwise each repeat every artist (and tour) in the catalogue, which makes the
    edit page huge and slow. The full list is sent once as JSON (``source`` is its element id) and the
    page fills a row's options when it's opened. Validation still uses the field's whole queryset.
    """

    def __init__(self, source: str, attrs=None):
        super().__init__(attrs)
        self.source = source

    def optgroups(self, name, value, attrs=None):
        chosen = [v for v in value if v not in (None, "")]
        field = self.choices.field
        options = [self.create_option(name, "", field.empty_label or "", not chosen, 0, attrs=attrs)]
        for i, obj in enumerate(self.choices.queryset.filter(pk__in=chosen), start=1):
            options.append(self.create_option(name, str(obj.pk), field.label_from_instance(obj), True, i, attrs=attrs))
        return [(None, options, 0)]

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["widget"]["attrs"]["data-options"] = self.source
        return context


class EventArtistForm(BootstrapMixin, forms.ModelForm):
    new_artist = forms.CharField(
        label=_("New artist"), max_length=200, required=False,
        widget=forms.TextInput(attrs={"placeholder": _("…or type a new artist"), "class": "form-control form-control-sm mt-1"}),
    )

    class Meta:
        model = EventArtist
        fields = ["artist", "role", "billing_order", "start_time", "production"]
        labels = {"artist": _("Artist"), "role": _("Role"), "billing_order": _("Order"), "start_time": _("Time"),
                  "production": _("Tour")}
        widgets = {"start_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].required = False
        self.fields["billing_order"].required = False
        self.fields["artist"].required = False
        for field_name, source in (("artist", "artist-options"), ("production", "tour-options")):
            field = self.fields[field_name]
            field.widget = LazySelect(source, attrs=field.widget.attrs)
            field.widget.choices = field.choices
        tours = self.fields["production"]
        tours.queryset = Production.objects.exclude(event_type=EventType.FESTIVAL).select_related("artist")
        tours.label_from_instance = lambda p: f"{p.title} ({p.artist.name})" if p.artist_id else p.title
        tours.empty_label = gettext("No tour")

    def has_changed(self) -> bool:
        # A new row without a artist (picked or typed) is an unused blank row, whatever role/order say.
        if (not self.instance.pk and not self.data.get(self.add_prefix("artist"))
                and not (self.data.get(self.add_prefix("new_artist")) or "").strip()):
            return False
        return super().has_changed()

    def clean(self):
        cleaned = super().clean()
        name = (cleaned.get("new_artist") or "").strip()
        if cleaned.get("artist") and name:
            self.add_error("new_artist", gettext("Pick an artist or type a new one, not both."))
        elif not cleaned.get("artist") and not name and not cleaned.get("DELETE"):
            self.add_error("artist", gettext("Pick an artist or type a new one."))
        return cleaned

    def save(self, commit: bool = True):
        name = (self.cleaned_data.get("new_artist") or "").strip()
        if name and not self.cleaned_data.get("artist"):
            existing = next(
                (p for p in Artist.objects.filter(name__icontains=name[:3]) if p.name.casefold() == name.casefold()),
                None,
            )
            self.instance.artist = existing or Artist.objects.create(name=name[:200])
        return super().save(commit=commit)

    def clean_role(self) -> str:
        return self.cleaned_data.get("role") or EventArtist.Role.HEADLINER

    def clean_billing_order(self) -> int:
        return self.cleaned_data.get("billing_order") or 1


class BaseEventArtistFormSet(BaseInlineFormSet):
    """Acts added to a lineup start as Support: the rows "+ Add another act" adds (``empty_form``) and the
    blank row of an event that already has acts. A new event's first row stays Headliner."""

    event_type = ""  # set by the view from the event form, so each act's label can be checked against it

    def clean(self):
        super().clean()
        if not self.event_type:
            return
        allowed = allowed_roles(self.event_type)
        labels = dict(EventArtist.Role.choices)
        type_label = dict(EventType.choices).get(self.event_type, self.event_type)
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or form.cleaned_data.get("DELETE") or not form.has_changed() and not form.instance.pk:
                continue
            role = form.cleaned_data.get("role")
            if role and role not in allowed:
                form.add_error("role", gettext("%(role)s isn't a label for %(type)s events.") % {
                    "role": labels.get(role, role), "type": str(type_label).lower()})

    def _construct_form(self, i, **kwargs):
        form = super()._construct_form(i, **kwargs)
        if i >= self.initial_form_count() and self.initial_form_count():
            form.initial["role"] = EventArtist.Role.SUPPORT  # over the model's Headliner default
        return form

    @property
    def empty_form(self):
        form = super().empty_form
        form.initial["role"] = EventArtist.Role.SUPPORT
        return form


EventArtistFormSet = inlineformset_factory(
    Event,
    EventArtist,
    form=EventArtistForm,
    formset=BaseEventArtistFormSet,
    extra=1,
    can_delete=True,
)


class ArtistForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Artist
        fields = ["name", "kind", "country", "member_of", "bio", "image_url", "mbid"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 4}), "member_of": forms.SelectMultiple(attrs={"data-search-multi": "", "data-placeholder": _("Search bands…")})}
        labels = {"name": _("Name"), "kind": _("Kind"), "country": _("Country"), "bio": _("Bio"),
                  "image_url": _("Image URL"), "mbid": _("MusicBrainz ID")}
        help_texts = {"mbid": _("Optional. Helps match setlist.fm imports to this artist."),
                      "member_of": _("Bands this artist was in. Their songs played as "
                                     "covers get the band's own album chart.")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bands = Artist.objects.filter(kind=Artist.Kind.GROUP).order_by("name")
        if self.instance.pk:
            bands = bands.exclude(pk=self.instance.pk)
        self.fields["member_of"].queryset = bands


class VenueForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Venue
        fields = ["name", "address", "city", "region", "country", "capacity", "image_url"]
        labels = {"name": _("Name"), "address": _("Address"), "city": _("City"), "region": _("Region"),
                  "country": _("Country"), "capacity": _("Capacity"), "image_url": _("Photo URL")}


NEW_ARTIST_PREFIX = "new:"


class ArtistsOrNewField(forms.ModelMultipleChoiceField):
    """Pick artists from the catalog, or type new names (sent as "new:Name") to add them when the form saves.

    Cleans to a list of Artists and new names (strings); the form creates the new ones on save."""

    def clean(self, value):
        values = [str(v).strip() for v in (value or []) if str(v).strip()]
        names, picked = [], []
        for v in values:
            if v.startswith(NEW_ARTIST_PREFIX):
                name = " ".join(v[len(NEW_ARTIST_PREFIX):].split())[:200]
                if name and name.casefold() not in {n.casefold() for n in names}:
                    names.append(name)
            else:
                picked.append(v)
        artists = list(super().clean(picked)) if picked else []
        if self.required and not (artists or names):
            raise forms.ValidationError(self.error_messages["required"], code="required")
        return artists + names


def artists_for(items) -> list:
    """Artists for a cleaned ArtistsOrNewField value: typed names become artists (a known name is reused)."""
    from .models import normalize_name

    out = []
    for item in items:
        if isinstance(item, str):
            wanted = normalize_name(item)
            # Same name ignoring capitals and accents (narrowed by its longest word first).
            word = max(item.split(), key=len)
            known = next((a for a in Artist.objects.filter(name__icontains=word) if normalize_name(a.name) == wanted), None)
            item = known or Artist.objects.create(name=item)
        if item not in out:
            out.append(item)
    return out


PLAY_CREDIT_FIELDS = ("music_by", "lyrics_by", "authors")


class PlayForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Play
        fields = ["title", "music_by", "lyrics_by", "authors", "description", "image_url"]
        field_classes = {name: ArtistsOrNewField for name in PLAY_CREDIT_FIELDS}
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}
        labels = {"title": _("Title"), "music_by": _("Music"), "lyrics_by": _("Lyrics"), "authors": _("Author / book"),
                  "description": _("Description"), "image_url": _("Poster / image URL")}
        help_texts = {
            "music_by": _("Who composed the music (musicals, operas…)."),
            "lyrics_by": _("Who wrote the song lyrics."),
            "authors": _("Who wrote the play, or the book (the spoken script) of a musical."),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in PLAY_CREDIT_FIELDS:
            field = self.fields[name]
            field.widget.attrs.update({"data-search-multi": "", "data-allow-new": "",
                                       "data-placeholder": gettext("Search people, or type a new name…")})
            # Names typed in before a failed save show again as chosen.
            sent = self.data.getlist(self.add_prefix(name)) if hasattr(self.data, "getlist") else []
            typed = [v for v in sent if str(v).startswith(NEW_ARTIST_PREFIX)]
            if typed:
                field.widget.choices = list(field.choices) + [(v, v[len(NEW_ARTIST_PREFIX):]) for v in typed]

    def _save_m2m(self):
        for name in PLAY_CREDIT_FIELDS:
            self.cleaned_data[name] = artists_for(self.cleaned_data.get(name) or [])
        super()._save_m2m()
        self.instance.credit_stagings()  # stagings already added credit anyone new too


class ProductionForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Production
        fields = ["title", "event_type", "artist", "description", "image_url"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}
        labels = {"title": _("Title"), "event_type": _("Type"), "image_url": _("Poster / image URL"),
                  "artist": _("Artist"), "description": _("Description")}
        help_texts = {"artist": _("Whose tour or run this is. Leave empty for a festival.")}

    def clean_title(self) -> str:
        from django.utils.html import format_html

        title = " ".join((self.cleaned_data.get("title") or "").split())
        existing = Production.find_by_name(title, exclude_pk=self.instance.pk)
        if existing:
            raise forms.ValidationError(
                format_html(gettext('“{}” already exists: <a href="{}">open it</a> instead of creating a new one.'),
                            existing.title, existing.get_absolute_url())
            )
        return title


RATING_CHOICES = [("", _("No rating"))] + [(i, stars(i)) for i in range(1, 11)]


class LogForm(BootstrapMixin, forms.ModelForm):
    rating = forms.TypedChoiceField(
        label=_("Rating"), choices=RATING_CHOICES, coerce=int, empty_value=None, required=False
    )

    class Meta:
        model = Log
        fields = ["rating", "liked", "review", "contains_spoilers"]
        widgets = {"review": forms.Textarea(attrs={"rows": 5, "placeholder": _("Add a review…")})}
        labels = {"liked": _("♥ Liked it"), "review": _("Review"), "contains_spoilers": _("Contains spoilers")}


class EventListForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = EventList
        fields = ["title", "description", "is_ranked"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}
        labels = {"title": _("Title"), "description": _("Description")}


USERNAME_RE = r"^[A-Za-z0-9_.-]{3,30}$"


class ProfileForm(BootstrapMixin, forms.ModelForm):
    username = forms.RegexField(
        regex=USERNAME_RE,
        min_length=3,
        max_length=30,
        label=_("Username"),
        help_text=_("3–30 letters, numbers, dots, hyphens or underscores. Your profile lives at /u/<username>/."),
        error_messages={"invalid": _("Use only letters, numbers, dots, hyphens or underscores (3–30 characters).")},
    )
    # Not required: a form posted without it keeps the profile's language.
    language = forms.ChoiceField(label=_("Language"), choices=settings.LANGUAGES, required=False,
                                 help_text=_("The language En Vivo is shown in for you."))

    class Meta:
        model = Profile
        fields = ["display_name", "location", "home_city", "home_region", "home_country", "upcoming_local",
                  "upcoming_international", "language", "avatar_url", "bio", "thumbnail_display", "import_as_attended",
                  "home_followed_only", "follow_logged_artists"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}
        labels = {"display_name": _("Display name"), "location": _("Location"), "avatar_url": _("Avatar image URL"),
                  "bio": _("Bio")}
        help_texts = {
            "home_city": _("Upcoming events on the home page are shown for this city (or your country)."),
            "home_country": _("Also the default country for setlist.fm searches and new venues."),
            "home_region": _("Your state or region, as venues write it (e.g. Región Metropolitana)."),
            "upcoming_local": _("Shows headlined by artists from your country."),
            "upcoming_international": _("Shows headlined by artists from other countries."),
        }

    field_order = ["username", "display_name", "location", "home_country", "home_region", "home_city",
                   "upcoming_local", "upcoming_international", "home_followed_only", "follow_logged_artists",
                   "follow_logged_now", "language", "avatar_url", "bio"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].initial = self.instance.user.get_username()
        self.fields["username"].widget.attrs.update(
            {"autocomplete": "username", "autocapitalize": "none", "spellcheck": "false"}
        )
        for name in ("upcoming_local", "upcoming_international"):  # a form posted without them keeps the profile's
            self.fields[name].required = False
        # Regions as venues write them (setlist.fm, Google), so the home page can match them.
        self.fields["home_region"].widget.attrs["list"] = "region-options"
        regions = Venue.objects.exclude(region="")
        if self.instance.home_country:
            regions = regions.filter(country=self.instance.home_country)
        self.region_options = sorted(set(regions.values_list("region", flat=True)), key=str.casefold)[:300]
        # Countries with a known list of regions and cities pick from it (place-select.js); others type them.
        from .place_options import place_options

        self.place_options = place_options()
        self.fields["home_country"].widget.attrs["data-place-country"] = ""
        self.fields["home_region"].widget.attrs["data-place-region"] = ""
        self.fields["home_city"].widget.attrs["data-place-city"] = ""
        self.place_labels = {"choose": gettext("Choose…"), "other": gettext("Other city…"),
                             "otherPlaceholder": gettext("Type your city"),
                             "regionFirst": gettext("Choose your region first")}
        # Follow, once, every artist already in the diary (on its own, or along with "Follow the artists I log").
        from .models import seen_artist_ids

        unfollowed = len(seen_artist_ids(self.instance.user))
        if unfollowed:
            self.fields["follow_logged_now"] = forms.BooleanField(
                required=False,
                label=ngettext("Also follow the %(n)s artist you've already logged",
                               "Also follow the %(n)s artists you've already logged", unfollowed) % {"n": unfollowed},
                help_text=_("Every artist you saw at the shows in your diary that you don't follow yet."),
            )
            self.fields["follow_logged_now"].widget.attrs.update({"class": "form-check-input"})
            self.order_fields(self.field_order)

    def clean_upcoming_local(self) -> str:
        return self.cleaned_data.get("upcoming_local") or self.instance.upcoming_local

    def clean_upcoming_international(self) -> str:
        return self.cleaned_data.get("upcoming_international") or self.instance.upcoming_international

    def clean_language(self) -> str:
        return self.cleaned_data.get("language") or self.instance.language or settings.LANGUAGE_CODE

    def clean_username(self) -> str:
        from django.contrib.auth import get_user_model

        username = self.cleaned_data["username"].strip()
        taken = get_user_model().objects.filter(username__iexact=username).exclude(pk=self.instance.user_id)
        if taken.exists():
            raise forms.ValidationError(gettext("That username is taken."))
        return username

    def save(self, commit: bool = True):
        profile = super().save(commit=commit)
        user = self.instance.user
        username = self.cleaned_data.get("username")  # a sign-up step without it leaves the username alone
        if commit and username and user.get_username() != username:
            user.username = username
            user.save(update_fields=["username"])
        if commit and self.cleaned_data.get("follow_logged_now"):
            from .models import follow_seen_artists

            self.followed_now = follow_seen_artists(user)
        return profile


def favorite_choices(user=None):
    """The events you can pick as favourites: the ones in your diary (plus any already picked)."""
    from django.db.models import F, Q
    from django.db.models.functions import Lower

    events = Event.objects.select_related("venue")
    if user is not None:
        events = events.filter(Q(logs__user=user) | Q(favorited_by__user=user)).distinct()
    return events.order_by(Lower("title"), F("date").asc(nulls_last=True))


class EventChoiceField(forms.ModelChoiceField):
    """“Lollapalooza Chile — Parque Cerrillos · 15 Mar 2024”: the event, then where and when."""

    def label_from_instance(self, event):
        details = " · ".join(
            bit for bit in [event.venue.name if event.venue_id else "",
                            formats.date_format(event.date, "j M Y") if event.date else gettext("date not added")]
            if bit
        )
        return f"{event.title} — {details}"


class FavoritesForm(BootstrapMixin, forms.Form):
    """Four optional slots for a user's favourite events. A festival slot can also pick up to two acts from
    its lineup that the user saw (``slot_N_act_1`` / ``slot_N_act_2``) to show on the card instead of the
    headliners.

    The act dropdowns only carry the picked festival's acts; favorites-form.js refills them from ``lineups``
    when another event is picked (a full list per dropdown made the page very heavy).
    """

    ACTS = 2

    def __init__(self, *args, events=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if events is None:
            events = favorite_choices(user)
        # Every festival you could pick, with the acts you saw there (in billing order).
        festivals = events.filter(event_type=EventType.FESTIVAL)
        links = (EventArtist.objects.filter(event__in=festivals).exclude(role__in=CREDIT_ROLES)
                 .select_related("artist").order_by("billing_order", "artist__name"))
        seen = None
        if user is not None:
            seen = set(ActLog.objects.filter(log__user=user, log__event__in=festivals)
                       .values_list("log__event_id", "artist_id"))
        self.lineups: dict[int, list[dict]] = {}
        for link in links:
            if seen is None or (link.event_id, link.artist_id) in seen:
                self.lineups.setdefault(link.event_id, []).append({"id": link.artist_id, "name": link.artist.name})
        for i in range(1, FavoriteEvent.MAX + 1):
            self.fields[f"slot_{i}"] = EventChoiceField(
                queryset=events, required=False, label=gettext("Favourite %(number)s") % {"number": i}, empty_label="—"
            )
            self.fields[f"slot_{i}"].widget.attrs.update({"class": "form-select", "data-favorite-slot": i})
            lineup = self.lineups.get(self._picked_event_id(i), [])
            for n in range(1, self.ACTS + 1):
                empty = gettext("Headliners") if n == 1 else "—"
                field = forms.CharField(required=False, label=gettext("Act %(number)s") % {"number": n}, widget=forms.Select(
                    choices=[("", empty)] + [(str(a["id"]), a["name"]) for a in lineup]))
                field.widget.attrs.update({"class": "form-select form-select-sm", "data-favorite-act": i})
                self.fields[f"slot_{i}_act_{n}"] = field

    def _picked_event_id(self, i: int) -> int | None:
        """The event in slot ``i`` as submitted (or as saved, before submitting)."""
        value = self.data.get(f"slot_{i}") if self.is_bound else self.initial.get(f"slot_{i}")
        value = getattr(value, "pk", value)
        return int(value) if str(value or "").isdigit() else None

    def slots(self) -> list[dict]:
        """For the template: each slot's event field and its act fields."""
        return [{"number": i, "event": self[f"slot_{i}"],
                 "acts": [self[f"slot_{i}_act_{n}"] for n in range(1, self.ACTS + 1)]}
                for i in range(1, FavoriteEvent.MAX + 1)]

    def clean(self):
        cleaned = super().clean()
        chosen = [cleaned.get(f"slot_{i}") for i in range(1, FavoriteEvent.MAX + 1)]
        picked = [e.pk for e in chosen if e]
        if len(picked) != len(set(picked)):
            raise forms.ValidationError(gettext("Each favourite must be a different event."))
        acts = {}
        for i, event in enumerate(chosen, start=1):
            lineup = {a["id"] for a in self.lineups.get(event.pk, [])} if event else set()
            ids = []
            for n in range(1, self.ACTS + 1):
                value = str(cleaned.get(f"slot_{i}_act_{n}") or "")
                # Only acts you saw at this festival; anything else (another festival's act, not a
                # festival, picked twice) is dropped.
                if value.isdigit() and int(value) in lineup and int(value) not in ids:
                    ids.append(int(value))
            acts[i] = ids
        artists = Artist.objects.in_bulk([pk for ids in acts.values() for pk in ids])
        for i, ids in acts.items():
            for n in range(1, self.ACTS + 1):
                cleaned[f"slot_{i}_act_{n}"] = artists.get(ids[n - 1]) if n <= len(ids) else None
        return cleaned

    def ordered_favorites(self) -> list[tuple]:
        """[(event, [acts])] in slot order, empty slots skipped."""
        result = []
        for i in range(1, FavoriteEvent.MAX + 1):
            event = self.cleaned_data.get(f"slot_{i}")
            if event:
                acts = [self.cleaned_data.get(f"slot_{i}_act_{n}") for n in range(1, self.ACTS + 1)]
                result.append((event, [a for a in acts if a is not None]))
        return result

    def save(self, user) -> None:
        """Replace the user's favourites with these."""
        from django.db import transaction

        with transaction.atomic():
            FavoriteEvent.objects.filter(user=user).delete()
            FavoriteEvent.objects.bulk_create([
                FavoriteEvent(user=user, event=event, position=i,
                              first_act=(acts + [None, None])[0], second_act=(acts + [None, None])[1])
                for i, (event, acts) in enumerate(self.ordered_favorites(), start=1)
            ])

    @staticmethod
    def initial_for(user) -> dict:
        """The form's starting values: the user's saved favourites."""
        initial = {}
        for i, fav in enumerate(FavoriteEvent.objects.filter(user=user).order_by("position"), start=1):
            initial.update({f"slot_{i}": fav.event_id, f"slot_{i}_act_1": fav.first_act_id or "",
                            f"slot_{i}_act_2": fav.second_act_id or ""})
        return initial


class CommentForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 3, "placeholder": _("Reply…"), "maxlength": 2000})}
        labels = {"body": ""}


class FeedbackForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ["kind", "message"]
        labels = {"kind": _("What is it?"), "message": _("Tell us")}
        widgets = {
            "kind": forms.RadioSelect,
            "message": forms.Textarea(attrs={"rows": 6, "placeholder": _("What happened, or what would you like? "
                                                                         "For bugs: what you did and what you expected.")}),
        }


class StagingForm(BootstrapMixin, forms.ModelForm):
    """A staging's own details: its name, play, description and the photo its dates share."""

    class Meta:
        model = Staging
        fields = ["title", "play", "description", "image_url", "image_display"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}
        help_texts = {"image_url": _("Every date without a photo of its own shows this one.")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["image_display"].required = False

    def clean_image_display(self) -> str:
        return self.cleaned_data.get("image_display") or Event.Thumbnail.FIT
