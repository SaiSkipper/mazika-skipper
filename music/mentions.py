"""@mentions in comments and replies: "@sara" links to sara's profile.

Only names of existing accounts become links; anything else stays plain text.
Usernames are unique regardless of letter case, so "@Sara" means sara too.
"""
import re
from functools import reduce
from operator import or_

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.urls import reverse
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

# SQLite refuses one condition with more than 1000 parts, so a page that mentions more names than this
# looks them up in several queries.
NAMES_PER_QUERY = 200

# A username as Django allows it (letters in any script, digits, . + - _), not ending in "."
# so that "@sara." at the end of a sentence still means sara. Not preceded by a word
# character, so e-mail addresses are left alone.
MENTION = re.compile(r"(?<![\w@])@([\w.+-]*[\w+-])")


def mentioned_names(text):
    return set(MENTION.findall(text or ""))


def find_accounts(names):
    """Map each mentioned name, lowercased, to the username of its account, in one query for any ordinary page."""
    names = sorted({name.lower() for name in names})
    accounts = {}
    for start in range(0, len(names), NAMES_PER_QUERY):
        match_any = reduce(or_, (Q(username__iexact=name) for name in names[start:start + NAMES_PER_QUERY]))
        usernames = get_user_model().objects.filter(match_any).values_list("username", flat=True)
        accounts.update({username.lower(): username for username in usernames})
    return accounts


def render_with_mentions(text, accounts):
    """Escape `text`, link mentions of `accounts` (from find_accounts), and keep its line breaks.

    A mention shows the account's own spelling: "@Sara" is displayed as "@sara"."""
    def link(match):
        name = accounts.get(match.group(1).lower())
        if name is None:
            return match.group(0)
        return format_html('<a class="mention" href="{}">@{}</a>', reverse("public_profile", args=[name]), name)

    escaped = escape(text or "")
    # Escaping leaves the characters a username can contain unchanged, so the
    # pattern finds the same names in the escaped text.
    return mark_safe(MENTION.sub(link, escaped).replace("\n", "<br>"))
