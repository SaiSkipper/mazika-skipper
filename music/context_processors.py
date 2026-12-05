def language(request):
    """`is_ar` for templates: True when the page is shown in Arabic."""
    code = getattr(request, "LANGUAGE_CODE", "ar") or "ar"
    return {"is_ar": code.startswith("ar")}
