"""Shared runtime path resolution and secret bootstrapping.

Both ``main/settings.py`` and ``launcher.py`` import from this module so they
always agree on where user data, runtime assets, logs, backups, and secrets
live. Keep this module free of Django imports so ``launcher.py`` can call it
before ``django.setup()``.
"""

from __future__ import annotations

import logging
import os
import secrets
import sys
from collections.abc import Mapping, MutableMapping
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def resolve_data_dir(
    env: Mapping[str, str] | None = None,
    *,
    frozen: bool | None = None,
) -> Path:
    """Resolve the writable user-data directory.

    Precedence:
      1. Explicit ``QUOTEX_DATA_DIR`` environment variable (when non-empty).
      2. Frozen mode: ``%LOCALAPPDATA%\\QuoteX\\data`` (with a safe home-folder
         fallback if ``LOCALAPPDATA`` is unset).
      3. Dev mode: the repository root (unchanged from ``run.ps1``).
    """
    source_env = os.environ if env is None else env
    override = (source_env.get("QUOTEX_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()

    use_frozen = is_frozen() if frozen is None else frozen
    if use_frozen:
        local_app_data = (source_env.get("LOCALAPPDATA") or "").strip()
        if local_app_data:
            return (Path(local_app_data) / "QuoteX" / "data").resolve()
        if os.name == "nt":
            return (Path.home() / "AppData" / "Local" / "QuoteX" / "data").resolve()
        return (Path.home() / ".local" / "share" / "QuoteX" / "data").resolve()

    return Path(__file__).resolve().parent.parent


def resolve_runtime_dir(*, frozen: bool | None = None) -> Path:
    """Resolve the read-only bundled runtime directory."""
    use_frozen = is_frozen() if frozen is None else frozen
    if use_frozen:
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def ensure_secrets(
    env_file: Path,
    *,
    environ: MutableMapping[str, str] | None = None,
    logger: logging.Logger | None = None,
) -> None:
    """Ensure ``SECRET_KEY`` and ``AI_ENCRYPTION_KEY`` exist in ``env_file``.

    Existing non-empty values in ``env_file`` are NEVER overwritten — changing
    ``AI_ENCRYPTION_KEY`` would make saved AI settings permanently unreadable,
    and changing ``SECRET_KEY`` would invalidate active sessions. Secret values
    are never written to logs.
    """
    from cryptography.fernet import Fernet
    from dotenv import dotenv_values, set_key

    target_env = os.environ if environ is None else environ
    values = dotenv_values(env_file) if env_file.is_file() else {}

    def _ensure_one(name: str, generator) -> None:
        existing = (values.get(name) or "").strip()
        if existing:
            target_env.setdefault(name, existing)
            return

        # Respect a value already supplied externally if not yet persisted,
        # otherwise generate a fresh cryptographically random secret.
        env_existing = (target_env.get(name) or "").strip()
        value = env_existing or generator()
        try:
            env_file.parent.mkdir(parents=True, exist_ok=True)
            set_key(env_file, name, value)
            if logger is not None:
                logger.info("Generated %s into %s", name, env_file)
        except OSError:
            if logger is not None:
                logger.warning("Could not write %s to %s", name, env_file)
        target_env[name] = value

    _ensure_one("SECRET_KEY", lambda: secrets.token_urlsafe(50))
    _ensure_one("AI_ENCRYPTION_KEY", lambda: Fernet.generate_key().decode("ascii"))
