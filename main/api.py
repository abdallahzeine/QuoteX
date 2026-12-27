"""Behaviour shared by every API call."""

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
def api_not_found(request):
    """Unknown /api/ addresses must not fall through to the app's HTML."""
    return JsonResponse({"detail": "Not found."}, status=404)
