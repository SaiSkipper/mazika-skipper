from django.conf import settings
from django.http import HttpResponse


class RequestSizeLimitMiddleware:
    """Refuse requests whose body is larger than settings.MAX_REQUEST_BYTES.

    Django only checks an image's size after the whole upload has been received
    and written to disk. This rejects an oversized request from its declared
    Content-Length before the body is read. A front web server (nginx's
    client_max_body_size, for example) should enforce the same limit too.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            return HttpResponse("Invalid Content-Length.", status=400)
        if length > settings.MAX_REQUEST_BYTES:
            return HttpResponse("Upload too large.", status=413)
        return self.get_response(request)
