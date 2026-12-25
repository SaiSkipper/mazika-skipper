"""Quick reactions to a song: like, it's ok, meh, dislike. One per listener per song."""
from django.db.models import Count

from .models import REACTIONS, SongReaction


def _row(counts, mine):
    return [{"kind": kind, "arabic": arabic, "english": english, "count": counts.get(kind, 0), "mine": kind == mine}
            for kind, arabic, english in REACTIONS]


def add_reactions(songs, user):
    """Gives each song in the list `reaction_row` (what the buttons show) and `likes`, in two queries at most."""
    songs = list(songs)
    found = SongReaction.objects.filter(song__in=[song.pk for song in songs])
    counts = {}
    for item in found.order_by().values("song", "kind").annotate(count=Count("id")):
        counts.setdefault(item["song"], {})[item["kind"]] = item["count"]
    mine = dict(found.filter(user=user).values_list("song", "kind")) if user.is_authenticated else {}
    for song in songs:
        song.reaction_row = _row(counts.get(song.pk, {}), mine.get(song.pk))
        song.likes = counts.get(song.pk, {}).get("like", 0)
    return songs


def react(song, user, kind):
    """Saves the listener's reaction. Choosing the same one again takes it back."""
    if song.reactions.filter(user=user, kind=kind).delete()[0]:
        return
    song.reactions.update_or_create(user=user, defaults={"kind": kind})
