#!/usr/bin/env python3
"""
QuoteX backend entrypoint — packaged as QuoteXBackend.exe inside the desktop app.

The Rust desktop shell (QuoteX.exe) starts this binary hidden (CREATE_NO_WINDOW)
on 127.0.0.1 with an explicit port, per-start health token, and data directory.
Because this stays a console executable, administrators can also run management
commands directly from a terminal with visible output:

    QuoteXBackend.exe manage createsuperuser
    QuoteXBackend.exe --data-dir <path> manage <command> [args...]

And the legacy QuoteX 0.2 transfer Tkinter tool uses the exact same data folder:

    QuoteXBackend.exe legacy-transfer
    python launcher.py legacy-transfer      (dev)
"""

from __future__ import annotations

import json
import logging
import os
import sys
import traceback
from pathlib import Path

from main.db_upgrade import DatabaseUpgradeError, migrate_with_backup
from main.paths import ensure_secrets, is_frozen, resolve_data_dir

ERROR_MARKER = "QUOTEX_ERROR_JSON:"


def _parse_leading_options(argv: list[str]) -> tuple[list[str], str | None, int | None]:
    """Extract optional leading ``--data-dir`` and ``--port`` flags before any
    subcommand (``manage``, ``legacy-transfer``) so subcommand flags pass
    through untouched."""
    data_dir: str | None = None
    port: int | None = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--data-dir" and i + 1 < len(argv):
            data_dir = argv[i + 1]
            i += 2
        elif arg.startswith("--data-dir="):
            data_dir = arg.split("=", 1)[1]
            i += 1
        elif arg == "--port" and i + 1 < len(argv):
            port = int(argv[i + 1])
            i += 2
        elif arg.startswith("--port="):
            port = int(arg.split("=", 1)[1])
            i += 1
        else:
            break
    return argv[i:], data_dir, port


def _configure_logging(logs_dir: Path, *, frozen: bool) -> logging.Logger:
    logger = logging.getLogger("quotex.launcher")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    # The desktop shell already writes this process's stderr to backend.log.
    if frozen and not os.environ.get("QUOTEX_HEALTH_TOKEN"):
        try:
            logs_dir.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(logs_dir / "backend.log", encoding="utf-8")
            fh.setFormatter(fmt)
            logger.addHandler(fh)
        except OSError:
            pass
    return logger


def _emit_structured_error(title: str, message: str) -> None:
    """Emit a single-line structured error on stderr for the desktop shell."""
    payload = json.dumps({"title": title, "message": message}, ensure_ascii=True)
    print(f"{ERROR_MARKER}{payload}", file=sys.stderr, flush=True)


def _ensure_data_dirs(data_dir: Path, logger: logging.Logger) -> None:
    for sub in (data_dir, data_dir / "media", data_dir / "logs"):
        try:
            sub.mkdir(parents=True, exist_ok=True)
        except OSError as exc:  # pragma: no cover - defensive
            logger.warning("Could not create directory %s: %s", sub, exc)


def _bootstrap_django() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "main.settings")
    import django

    django.setup()


def _log_paths(logger: logging.Logger, *, frozen: bool) -> None:
    from django.conf import settings as _s

    logger.info(
        "FROZEN=%s sys.executable=%s _MEIPASS=%s",
        frozen,
        sys.executable,
        getattr(sys, "_MEIPASS", None),
    )
    logger.info("DATA_DIR=%s", getattr(_s, "DATA_DIR", "?"))
    for name in ("STATIC_ROOT", "FRONTEND_DIST_DIR", "MEDIA_ROOT"):
        val = getattr(_s, name, None)
        try:
            exists = Path(str(val)).exists() if val is not None else False
        except Exception:
            exists = "?"
        logger.info("%s=%s exists=%s", name, val, exists)


def _run_management(argv: list[str]) -> int:
    from django.core.management import execute_from_command_line

    execute_from_command_line(["manage.py", *argv])
    return 0


def _run_migrations(data_dir: Path, logger: logging.Logger, *, gui: bool = False) -> None:
    try:
        migrate_with_backup(data_dir, logger=logger)
    except DatabaseUpgradeError as exc:
        logger.error("Database upgrade failed: %s", exc)
        _emit_structured_error("Database upgrade failed", str(exc))
        if gui:
            try:
                import tkinter as tk
                from tkinter import messagebox

                root = tk.Tk()
                root.withdraw()
                messagebox.showerror("QuoteX — Database upgrade failed", str(exc))
                root.destroy()
            except Exception:
                pass
        raise SystemExit(1) from exc


def _serve(port: int, logger: logging.Logger) -> None:
    try:
        from waitress import serve as waitress_serve
    except ImportError as exc:
        msg = "Waitress is not installed. Install it with: pip install waitress"
        _emit_structured_error("Backend startup failed", msg)
        raise SystemExit(1) from exc

    from django.core.wsgi import get_wsgi_application

    application = get_wsgi_application()
    logger.info("Starting QuoteX backend on http://127.0.0.1:%d", port)
    try:
        waitress_serve(application, host="127.0.0.1", port=port)
    except OSError as exc:
        msg = (
            f"QuoteX could not bind to 127.0.0.1:{port} ({exc}). "
            "Close any other program using that port and try again."
        )
        logger.error(msg)
        _emit_structured_error("Port unavailable", msg)
        raise SystemExit(1) from exc


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        rest, cli_data_dir, cli_port = _parse_leading_options(raw_argv)
    except ValueError as exc:
        _emit_structured_error("Invalid startup option", str(exc))
        print(f"Invalid option: {exc}", file=sys.stderr)
        return 2

    if cli_data_dir:
        os.environ["QUOTEX_DATA_DIR"] = str(Path(cli_data_dir).expanduser().resolve())
    if cli_port is not None:
        os.environ["QUOTEX_PORT"] = str(cli_port)

    frozen = is_frozen()
    data_dir = resolve_data_dir(frozen=frozen)
    logs_dir = data_dir / "logs"
    env_file = data_dir / ".env"

    logger = _configure_logging(logs_dir, frozen=frozen)
    _ensure_data_dirs(data_dir, logger)

    if frozen:
        from dotenv import load_dotenv

        if env_file.is_file():
            # Shell-supplied env vars (QUOTEX_PORT, QUOTEX_HEALTH_TOKEN,
            # QUOTEX_DATA_DIR) always win over .env values.
            load_dotenv(env_file, override=False)
        ensure_secrets(env_file, logger=logger)

    port = int(os.environ.get("QUOTEX_PORT", "8000"))

    _bootstrap_django()
    _log_paths(logger, frozen=frozen)

    management_mode = bool(rest and rest[0] == "manage")
    transfer_mode = bool(rest and rest[0] == "legacy-transfer")

    if management_mode:
        return _run_management(rest[1:])

    if transfer_mode:
        _run_migrations(data_dir, logger, gui=True)
        from backend.services.legacy_transfer_app import main as transfer_main

        logger.info("Starting Legacy Data Transfer UI (data_dir=%s)", data_dir)
        return transfer_main()

    _run_migrations(data_dir, logger, gui=False)
    _serve(port, logger)
    return 0


def _cli() -> None:
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - last-resort safety net
        tb = traceback.format_exc()
        log = logging.getLogger("quotex.launcher")
        try:
            log.critical("QuoteX backend crashed:\n%s", tb)
        except Exception:
            pass
        detail = str(exc).strip() or exc.__class__.__name__
        _emit_structured_error("QuoteX failed to start", detail)
        print(tb, file=sys.stderr, flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    _cli()
