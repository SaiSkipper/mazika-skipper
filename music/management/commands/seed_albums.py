from django.core.management.base import BaseCommand
from .seed_songs import Command as SeedSongsCommand


class Command(SeedSongsCommand):
    help = "Compatibility alias for the seed_songs command."
