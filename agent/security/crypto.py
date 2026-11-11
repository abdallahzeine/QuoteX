"""Secrets at rest: Fernet with the module's own key (SPEC 14).

The key comes from ``AGENT["ENCRYPTION_KEY"]``, else the ``AGENT_ENCRYPTION_KEY``
environment variable, else the env file (``BASE_DIR/.env`` unless ``AGENT["ENV_FILE"]``),
else it is generated on first use and appended to that env file. A key read from or
generated into the env file is kept in this module, never written to ``os.environ``, so
child processes (stdio MCP servers) cannot inherit it from this module. There is no
fallback to ``AI_ENCRYPTION_KEY`` or ``SECRET_KEY``.

An empty string means "no secret" and is stored as an empty string.
"""

import json
import os
import threading
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from dotenv import dotenv_values

from agent.conf import agent_conf

KEY_ENV = "AGENT_ENCRYPTION_KEY"
_generate_lock = threading.Lock()
_file_keys: dict[Path, str] = {}  # env file -> the key read from it or generated into it


class EncryptionKeyError(ImproperlyConfigured):
    """The configured key is not a valid Fernet key."""


class DecryptionError(Exception):
    """A stored value cannot be decrypted with the current key."""

    def __init__(self, message="The stored secret cannot be decrypted; re-enter the key."):
        super().__init__(message)


def env_file_path() -> Path:
    configured = agent_conf.ENV_FILE
    return Path(configured) if configured else Path(settings.BASE_DIR) / ".env"


def _key_from_env_file(path: Path) -> str:
    if not path.is_file():
        return ""
    return (dotenv_values(path).get(KEY_ENV) or "").strip()


def _append_key(path: Path, key: str) -> None:
    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    separator = "" if not existing or existing.endswith("\n") else "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{separator}{KEY_ENV}={key}\n")


def _generated_key() -> str:
    path = env_file_path()
    with _generate_lock:
        key = _file_keys.get(path) or _key_from_env_file(path)
        if not key:
            key = Fernet.generate_key().decode()
            _append_key(path, key)
        _file_keys[path] = key
        return key


def get_key() -> str:
    return (agent_conf.ENCRYPTION_KEY or os.environ.get(KEY_ENV, "").strip()
            or _generated_key())


def _fernet() -> Fernet:
    try:
        return Fernet(get_key().encode())
    except (ValueError, TypeError) as error:
        raise EncryptionKeyError(f"{KEY_ENV} is not a valid Fernet key.") from error


def encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError, TypeError) as error:
        raise DecryptionError() from error


def encrypt_json(value: dict) -> str:
    return encrypt(json.dumps(value)) if value else ""


def decrypt_json(token: str) -> dict:
    return json.loads(decrypt(token)) if token else {}


def secret_hint(secret: str) -> str:
    """The last four characters, for "has a key ending in ...". Empty for short secrets."""
    return secret[-4:] if secret and len(secret) > 4 else ""
