from django.apps import AppConfig
from django.utils.functional import lazy
from django.utils.translation import get_language


def _app_name():
    return "Music" if (get_language() or "ar").startswith("en") else "الموسيقى"


class MusicConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "music"
    verbose_name = lazy(_app_name, str)()
