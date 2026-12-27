"""Behaviour shared by every API call."""

import hmac

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.exceptions import NotAuthenticated
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """Mark "not signed in", so the app can tell it from a permission or CSRF
    refusal: all three are a 403."""
    response = exception_handler(exc, context)
    if isinstance(exc, NotAuthenticated):
        response.data["code"] = exc.get_codes()
    return response


@csrf_exempt
def api_health(request):
    """Lightweight health check used by the desktop shell to verify it is
    talking to its own backend instance on 127.0.0.1."""
    if request.method != "GET":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = getattr(settings, "QUOTEX_HEALTH_TOKEN", "") or ""
    if expected:
        provided = request.headers.get("X-QuoteX-Token", "")
        if not hmac.compare_digest(provided, expected):
            resp = JsonResponse({"detail": "Forbidden."}, status=403)
            resp["Cache-Control"] = "no-store"
            return resp
        payload = {"status": "ok", "app": "quotex", "token": expected}
    else:
        payload = {"status": "ok", "app": "quotex"}

    resp = JsonResponse(payload, status=200)
    resp["Cache-Control"] = "no-store"
    return resp


@csrf_exempt
def api_not_found(request):
    """Unknown /api/ addresses must not fall through to the app's HTML."""
    return JsonResponse({"detail": "Not found."}, status=404)
