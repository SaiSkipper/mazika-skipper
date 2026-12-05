"""@mentions in comments and replies: "@sara" links to sara's profile.

Only names of existing accounts become links; anything else stays plain text.
"""
import re

from django.urls import reverse
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

# A username as Django allows it (letters in any script, digits, . + - _), not ending in "."
# so that "@sara." at the end of a sentence still means sara. Not preceded by a word
# character, so e-mail addresses are left alone.
MENTION = re.compile(r"(?<![\w@])@([\w.+-]*[\w+-])")


def mentioned_names(text):
    return set(MENTION.findall(text or ""))


def render_with_mentions(text, known_names):
    """Escape `text`, link mentions of `known_names`, and keep its line breaks."""
    def link(match):
        name = match.group(1)
        if name not in known_names:
            return match.group(0)
        return format_html('<a class="mention" href="{}">@{}</a>', reverse("public_profile", args=[name]), name)

    escaped = escape(text or "")
    # Escaping leaves the characters a username can contain unchanged, so the
    # pattern finds the same names in the escaped text.
    return mark_safe(MENTION.sub(link, escaped).replace("\n", "<br>"))
