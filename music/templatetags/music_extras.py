from django import template

from music.models import GENRE_EN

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
