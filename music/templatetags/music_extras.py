from django import template

register = template.Library()

GENRE_EN = {
    "روك عربي": "Arabic Rock",
    "طرب عربي": "Arabic Classics",
    "بوب": "Pop",
    "هيب هوب": "Hip-Hop",
    "إندي عربي": "Arabic Indie",
    "إندي بوب": "Indie Pop",
    "جاز": "Jazz",
    "كلاسيكي": "Classical",
    "إلكتروني": "Electronic",
    "متنوع": "Various",
}


@register.filter
def genre_name(value, language):
    return GENRE_EN.get(value, value) if str(language).startswith("en") else value
