import ipaddress
import socket
from urllib.parse import urlparse

from django.conf import settings
from django.urls import path
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..ai_crypto import api_key_hint, decrypt_secret, encrypt_secret
from ..models import UserAISettings

_EMPTY = {
    "base_url": "",
    "model_id": "",
    "has_api_key": False,
    "api_key_hint": "",
}


def _payload(row: UserAISettings | None) -> dict:
    if row is None:
        return dict(_EMPTY)
    plain = decrypt_secret(row.encrypted_api_key) if row.encrypted_api_key else ""
    return {
        "base_url": row.base_url or "",
        "model_id": row.model_id or "",
        "has_api_key": bool(plain),
        "api_key_hint": api_key_hint(plain),
    }


def validate_ai_base_url(url: str) -> str | None:
    """Return error message or None if ok."""
    url = (url or "").strip()
    if not url:
        return "base_url is required."
    try:
        parsed = urlparse(url)
    except Exception:
        return "base_url is not a valid URL."
    if parsed.scheme not in ("http", "https"):
        return "base_url must be http or https."
    if not parsed.netloc:
        return "base_url must include a host."
    if parsed.username or parsed.password:
        return "base_url must not contain embedded credentials."
    if not settings.DEBUG and parsed.scheme != "https":
        return "base_url must use HTTPS."
    if not getattr(settings, "AI_ALLOW_PRIVATE_BASE_URLS", False):
        try:
            addresses = {
                item[4][0]
                for item in socket.getaddrinfo(parsed.hostname, parsed.port or 443)
            }
        except OSError:
            return "base_url host could not be resolved."
        if any(not ipaddress.ip_address(address).is_global for address in addresses):
            return "base_url must resolve to a public address."
    return None


class AISettingsView(APIView):
    def get(self, request):
        row = UserAISettings.objects.filter(user=request.user).first()
        return Response(_payload(row))

    def put(self, request):
        base_url = (request.data.get("base_url") or "").strip()
        model_id = (request.data.get("model_id") or "").strip()
        api_key = request.data.get("api_key", None)
        row = UserAISettings.objects.filter(user=request.user).first()

        errors = {}
        url_err = validate_ai_base_url(base_url)
        if url_err:
            errors["base_url"] = [url_err]
        if not model_id:
            errors["model_id"] = ["model_id is required."]
        if api_key is not None and api_key != "" and not str(api_key).strip():
            errors["api_key"] = ["api_key cannot be blank whitespace."]
        if not str(api_key or "").strip() and not (row and row.encrypted_api_key):
            errors["api_key"] = ["api_key is required."]
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)

        if row is None:
            row = UserAISettings(user=request.user)
        row.base_url = base_url
        row.model_id = model_id
        if api_key is not None and str(api_key).strip():
            row.encrypted_api_key = encrypt_secret(str(api_key).strip())
        row.save()
        return Response(_payload(row))


urlpatterns = [
    path("api/ai-settings/", AISettingsView.as_view(), name="api_ai_settings"),
]
