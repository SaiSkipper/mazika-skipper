from django.apps import AppConfig

from .text import bilingual


class MusicConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "music"
    verbose_name = bilingual("الموسيقى", "Music")
