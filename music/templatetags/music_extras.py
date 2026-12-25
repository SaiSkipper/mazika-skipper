from django import template
from django.utils.html import format_html_join
from django.utils.text import Truncator

from music.genres import GENRE_LOOKS, look_of
from music.models import GENRE_EN, Song

register = template.Library()


@register.filter
def genre_name(value, language):
    return GENRE_EN.get(value, value) if str(language).startswith("en") else value


@register.filter
def ago(value, language):
    """'3 hours ago' in the page's language, or 'just now' for the last minute."""
    from django.utils import timezone
    from django.utils.timesince import timesince

    english = str(language).startswith("en")
    if (timezone.now() - value).total_seconds() < 60:
        return "just now" if english else "هلأ"
    return f"{timesince(value)} ago" if english else f"قبل {timesince(value)}"


@register.filter
def with_mentions(text, known_names):
    """Text with @mentions of existing accounts linked to their profiles."""
    from music.mentions import render_with_mentions

    return render_with_mentions(text, known_names or {})


@register.filter
def shown_name(user):
    """The name a listener chose to show, or their username."""
    from django.core.exceptions import ObjectDoesNotExist

    try:
        name = user.profile.display_name
    except ObjectDoesNotExist:
        name = ""
    return name or user.username


@register.filter
def has_display_name(user):
    """True when the shown name is not the username, so the @username is worth showing beside it."""
    return shown_name(user) != user.username


@register.filter
def genre_colours(genre):
    """The genre's colours as CSS variables, for a style attribute."""
    look = look_of(genre)
    return f"--ground:{look.ground};--on-ground:{look.ink}"


@register.filter
def title_scale(title):
    """How large a title is printed on its sleeve. sleeve.js follows the same steps."""
    length = len(title)
    return "is-short" if length <= 8 else "is-medium" if length <= 15 else "is-long"


@register.simple_tag
def sleeve_data(song):
    """The data- attributes the 3D scenes read to print a song's sleeve."""
    look = look_of(song.genre)
    values = {
        "title": song.title,
        "artist": song.artist,
        "year": song.year or "",
        "cover": song.cover,
        "ground": look.ground,
        "ink": look.ink,
        "room": song.tone,
        "story": Truncator(song.description).chars(420),
        "by": shown_name(song.submitted_by) if song.submitted_by else "",
    }
    return format_html_join(" ", 'data-{}="{}"', values.items())


@register.simple_tag
def genre_looks():
    """Every genre's look, for the submit page's live sleeve."""
    return {
        genre: {"ground": look.ground, "ink": look.ink, "room": look.room}
        for genre, look in GENRE_LOOKS.items()
    }


@register.simple_tag(takes_context=True)
def story_to_show(context):
    """Any published song that has both a cover and a story, for the pages where people sign in.
    The same one wherever a page asks for it."""
    request = context["request"]
    if hasattr(request, "story_to_show"):
        return request.story_to_show
    songs = Song.objects.filter(status="approved").exclude(description="").select_related("preview", "submitted_by__profile")
    with_cover = songs.exclude(cover_image="", cover_url="", preview__art_url="").exclude(
        cover_image="", cover_url="", preview__isnull=True)
    request.story_to_show = with_cover.order_by("?").first()
    return request.story_to_show
