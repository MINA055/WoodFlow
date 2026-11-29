from django.http import HttpResponse


def healthz(_request):
    """Minimal platform health endpoint; avoids exposing system details."""
    return HttpResponse("ok", content_type="text/plain", status=200)
