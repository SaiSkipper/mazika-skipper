from django.core.management.base import BaseCommand

from music.models import Song
from music.previews import preview_for


class Command(BaseCommand):
    help = "Look up the cover and the preview of every published song that has none yet."

    def handle(self, **options):
        for song in Song.objects.filter(status="approved").select_related("preview"):
            preview = preview_for(song)
            self.stdout.write(f"{'found  ' if preview.art_url else 'missing'} {preview.tone or '-------'} {song}")
