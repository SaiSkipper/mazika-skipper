from django.conf import settings


def client_ip(request):
    """The visitor's IP address, as trusted for login lockouts.

    X-Forwarded-For is only read when settings.PROXY_COUNT says how many proxies
    sit in front of Django. Each proxy appends the address it received the request
    from, so the entry PROXY_COUNT places from the right is the one the first
    trusted proxy saw; anything further left is supplied by the visitor and can
    be forged.
    """
    proxy_count = getattr(settings, "PROXY_COUNT", 0)
    if proxy_count > 0:
        forwarded = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if part.strip()]
        if len(forwarded) >= proxy_count:
            return forwarded[-proxy_count]
    return request.META.get("REMOTE_ADDR")
