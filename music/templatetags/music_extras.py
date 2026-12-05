from django import template

from music.models import GENRE_EN

register = template.Library()


@register.filter
def genre_name(value, language):
    return GENRE_EN.get(value, value) if str(language).startswith("en") else value
