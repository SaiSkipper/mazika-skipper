from django import template

from music.models import Song

register = template.Library()


@register.simple_tag
def review_queue(limit=6):
    """The oldest song requests still waiting for a moderator, for the admin dashboard."""
    pending = Song.objects.filter(status="pending").select_related("submitted_by").order_by("created_at")
    return {"songs": list(pending[:limit]), "count": pending.count()}
