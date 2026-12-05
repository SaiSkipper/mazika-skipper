"""Labels in Arabic or English. The project has no translation files, so labels
that Django shows on its own (the admin, form help) pick a language here."""
from django.utils.functional import lazy
from django.utils.translation import get_language


def in_language(arabic, english):
    return english if (get_language() or "ar").startswith("en") else arabic


# Evaluated each time it is shown, in the language of that request.
bilingual = lazy(in_language, str)
