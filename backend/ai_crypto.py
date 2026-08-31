from base64 import urlsafe_b64encode
from hashlib import sha256

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _fernet_key() -> bytes:
    raw = getattr(settings, "AI_ENCRYPTION_KEY", "") or ""
    if isinstance(raw, bytes):
        return raw
    raw = str(raw).strip()
    if raw:
        return raw.encode("ascii")
    if settings.DEBUG:
        # ponytail: local fallback keeps development setup-free
        return urlsafe_b64encode(sha256(settings.SECRET_KEY.encode("utf-8")).digest())
    raise ImproperlyConfigured("AI_ENCRYPTION_KEY is required when DEBUG is false.")


def encrypt_secret(plain: str) -> str:
    if not plain:
        return ""
    return Fernet(_fernet_key()).encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return Fernet(_fernet_key()).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def api_key_hint(plain: str) -> str:
    if not plain:
        return ""
    if len(plain) <= 4:
        return "****"
    return f"...{plain[-4:]}"
