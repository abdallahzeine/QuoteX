#!/usr/bin/env python3
"""
QuoteX launcher — the script that becomes QuoteX.exe.

Behaviour (the short, ordered routine described in Plan 4 / Phase A):

  1. Anchor every path to the .exe's own folder (frozen) or the project root
     (dev), so the writable, user-owned data (db.sqlite3, media/, .env) lives
     beside the executable and never inside the bundled runtime.
  2. Make sure the media/ folder exists.
  3. Load .env and ensure AI_ENCRYPTION_KEY is present, generating one on the
     very first run if missing and NEVER overwriting an existing key (changing
     it would make already-saved AI settings permanently unreadable).
  4. Initialise Django.
  5. Run database migrations automatically so a first launch simply creates a
     fresh database.
  6. Start the embedded Waitress WSGI server on the local address and open the
     default browser at the app's page.

Management mode
---------------
    QuoteX.exe manage <django-command> [args...]      (frozen)
    python launcher.py manage <django-command> [args...]   (dev)

lets an administrator run commands such as `createsuperuser` against the
frozen build.

Legacy transfer mode
--------------------
    QuoteX.exe legacy-transfer                        (frozen)
    python launcher.py legacy-transfer                (dev)

opens the desktop Tkinter UI for the legacy QuoteX 0.2 -> new database
transfer. It bootstraps Django and runs migrations in-process, then drives
``backend.services.legacy_import`` directly — no REST API involved. The old
0.2 folder stays strictly read-only.

The shipped build is windowed: no terminal, the server keeps running in the
background after the browser closes. Errors are written to QuoteX.log beside
the executable and a friendly Windows message box is shown instead of a raw
traceback. A second normal launch detects the
existing instance, reopens the browser, and exits instead of showing a
port-busy error.
"""

from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

# Windows-only: used for the friendly fatal-error message box in the windowed
# build. Imported lazily so non-Windows / dev runs don't care.
try:
    import ctypes
except ImportError:  # pragma: no cover - non-Windows
    ctypes = None  # type: ignore[assignment]


# --------------------------------------------------------------------------- #
# Path anchoring
# --------------------------------------------------------------------------- #
FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

MEDIA_DIR = BASE_DIR / "media"
ENV_FILE = BASE_DIR / ".env"
LOG_FILE = BASE_DIR / "QuoteX.log"

# Load .env early (frozen only) so values like QUOTEX_PORT reach the process
# environment for BOTH this launcher and Django settings consistently (the
# launcher reads QUOTEX_PORT below; settings reads it again during setup).
if FROZEN:
    from dotenv import load_dotenv
    if ENV_FILE.is_file():
        load_dotenv(ENV_FILE)

LOCAL_PORT = int(os.environ.get("QUOTEX_PORT", "8000"))
LOCAL_URL = f"http://127.0.0.1:{LOCAL_PORT}/"

# A windowed PyInstaller build has no console, so stdout/stderr are None.
WINDOWED = FROZEN and (sys.stdout is None or sys.stderr is None)
MANAGE_MODE = len(sys.argv) > 1 and sys.argv[1] == "manage"

# True when stdout is the log file itself (windowed server / transfer modes).
STDOUT_IS_LOG = False


def _open_own_console() -> bool:
    """Give the windowed build a console window for interactive `manage`
    commands (createsuperuser prompts for a username and password)."""
    if ctypes is None or not hasattr(ctypes, "WinDLL"):
        return False
    try:
        if not ctypes.windll.kernel32.AllocConsole():
            return False
        sys.stdin = open("CONIN$", "r", encoding="utf-8")
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1)
        sys.stderr = sys.stdout
        return True
    except OSError:
        return False


# --------------------------------------------------------------------------- #
# In a windowed build (a real double-click) there is no console, so stdout and
# stderr are None. Django management commands (migrate) and request logging
# write to them and would crash with "AttributeError: 'NoneType' object has no
# attribute 'write'". Redirect both to the log file before anything runs. (When
# launched from a terminal a windowed exe may inherit a console, masking this —
# a genuine double-click has none, so we must handle it.) Management mode gets
# its own console window instead so its prompts and output are usable.
# --------------------------------------------------------------------------- #
if WINDOWED and not (MANAGE_MODE and _open_own_console()):
    import io
    try:
        _stream = open(LOG_FILE, "a", encoding="utf-8")
    except OSError:
        _stream = io.StringIO()  # sink; never None, so writes never crash
    sys.stdout = _stream
    sys.stderr = _stream
    STDOUT_IS_LOG = True


# --------------------------------------------------------------------------- #
# Logging — writes to stdout, which is the log file in a windowed build and the
# console in dev / a console (debug) build.
# --------------------------------------------------------------------------- #
def _configure_logging() -> logging.Logger:
    logger = logging.getLogger("quotex.launcher")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    target = sys.stdout if sys.stdout else sys.stderr
    sh = logging.StreamHandler(target)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    # When stdout is a console (console build, or windowed `manage` mode) it is
    # not QuoteX.log, so mirror the launcher's own records to the file too — it
    # stays as the on-disk post-mortem after the window closes.
    if FROZEN and not STDOUT_IS_LOG:
        try:
            fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
            fh.setFormatter(fmt)
            logger.addHandler(fh)
        except OSError:
            pass
    return logger


log = _configure_logging()


# --------------------------------------------------------------------------- #
# .env + AI encryption key
# --------------------------------------------------------------------------- #
def _ensure_ai_key() -> None:
    """Make sure AI_ENCRYPTION_KEY exists in .env, generating one on first run.

    The key is NEVER overwritten once present: previously-saved AI settings are
    encrypted with it and would become unreadable if it changed.

    This only ever runs in the frozen build — in dev the project never touches
    .env, so the DEBUG-mode fallback key stays stable and an existing dev
    database's saved AI settings never silently break.
    """
    if not FROZEN:
        return

    from dotenv import dotenv_values, set_key
    from cryptography.fernet import Fernet

    values = dotenv_values(ENV_FILE)
    existing = (values.get("AI_ENCRYPTION_KEY") or "").strip()
    if existing:
        # Re-publish into the process environment in case settings is imported
        # before its own load_dotenv() runs.
        os.environ.setdefault("AI_ENCRYPTION_KEY", existing)
        return

    key = Fernet.generate_key().decode()
    try:
        set_key(ENV_FILE, "AI_ENCRYPTION_KEY", key)
    except Exception:
        # .env not writable / missing: still seed the process env so the app can
        # run this session, though the key won't persist.
        log.warning("Could not write AI_ENCRYPTION_KEY to %s", ENV_FILE)
    os.environ["AI_ENCRYPTION_KEY"] = key
    log.info("Generated a new AI_ENCRYPTION_KEY into %s", ENV_FILE)


def _ensure_media_dir() -> None:
    try:
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:  # pragma: no cover - very unlikely
        log.warning("Could not create media dir %s: %s", MEDIA_DIR, exc)


# --------------------------------------------------------------------------- #
# Django bootstrap
# --------------------------------------------------------------------------- #
def _bootstrap_django() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "main.settings")
    import django
    django.setup()


def _run_management(argv: list[str]) -> int:
    from django.core.management import execute_from_command_line
    # argv here is everything after the `manage` keyword, e.g. ['createsuperuser']
    try:
        execute_from_command_line(["manage.py", *argv])
    finally:
        if WINDOWED and not STDOUT_IS_LOG:
            # The console window was opened for this command alone and closes
            # with the process; keep it up so the output can be read.
            try:
                input("\nPress Enter to close...")
            except (EOFError, OSError):
                pass
    return 0


def _migrate() -> None:
    from django.core.management import call_command
    from django.db import OperationalError

    try:
        call_command("migrate", interactive=False, verbosity=1)
    except OperationalError as exc:
        log.error("Database migration failed: %s", exc)
        raise


# --------------------------------------------------------------------------- #
# Browser
# --------------------------------------------------------------------------- #
def _open_browser_later() -> None:
    def _wait_and_open() -> None:
        # Wait until the server is actually accepting connections, then open.
        import time
        for _ in range(50):  # ~5 s
            try:
                with socket.create_connection(("127.0.0.1", LOCAL_PORT), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.1)
        try:
            webbrowser.open(LOCAL_URL)
        except Exception:  # pragma: no cover - browser open is best-effort
            pass

    threading.Thread(target=_wait_and_open, daemon=True).start()


# --------------------------------------------------------------------------- #
# Stale one-file runtimes
# --------------------------------------------------------------------------- #
def _cleanup_stale_runtimes() -> None:
    """Remove runtime folders left in %TEMP% by earlier QuoteX runs.

    The one-file bootloader unpacks ~200 MB to a _MEI* folder per launch and
    deletes it on a normal exit, but ending QuoteX from Task Manager skips that
    cleanup. Only folders holding QuoteX's frontend_dist are touched, so other
    PyInstaller apps' folders are left alone.
    """
    own = getattr(sys, "_MEIPASS", None)
    if not own:
        return
    import shutil

    own_dir = Path(own).resolve()
    for folder in own_dir.parent.glob("_MEI*"):
        if folder == own_dir:
            continue
        stale = folder.name.endswith(".stale")
        if not stale and not (folder / "frontend_dist").is_dir():
            continue
        target = folder if stale else folder.with_name(folder.name + ".stale")
        if not stale:
            try:
                # Windows refuses the rename while another process (a running
                # instance, a manage command) still has files open inside it.
                folder.rename(target)
            except OSError:
                continue
        shutil.rmtree(target, ignore_errors=True)
        log.info("Removed stale runtime folder %s", folder)


# --------------------------------------------------------------------------- #
# Single-instance guard
# --------------------------------------------------------------------------- #
_single_instance_handle = None


def _acquire_single_instance() -> bool:
    """Return True for the first frozen instance, False for duplicates.

    A named Windows mutex is more reliable than probing the port: it detects
    another QuoteX process even while that process is still starting, and it
    does not confuse an unrelated program using the configured port with
    QuoteX. If mutex creation itself fails, fail open and let the normal port
    error path report any real conflict rather than blocking the user.
    """
    global _single_instance_handle

    # The packaged app is the desktop product. Do not affect normal development
    # workflows or non-Windows environments.
    if not FROZEN or ctypes is None or not hasattr(ctypes, "WinDLL"):
        return True

    try:
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = (
            wintypes.LPVOID,
            wintypes.BOOL,
            wintypes.LPCWSTR,
        )
        create_mutex.restype = wintypes.HANDLE
        handle = create_mutex(
            None,
            False,
            "Local\\QuoteX-SingleInstance",
        )
        if not handle:
            error = ctypes.get_last_error()
            log.warning(
                "Could not create the single-instance mutex (%s); "
                "continuing without the guard.",
                error,
            )
            return True

        already_exists = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
        if already_exists:
            close_handle = kernel32.CloseHandle
            close_handle.argtypes = (wintypes.HANDLE,)
            close_handle.restype = wintypes.BOOL
            close_handle(handle)
            return False

        # Keep the handle alive for the entire process lifetime. Windows removes
        # the named mutex after the final handle closes when the app exits.
        _single_instance_handle = handle
        return True
    except Exception as exc:  # pragma: no cover - defensive Windows fallback
        log.warning(
            "Could not initialize the single-instance guard (%s); "
            "continuing without it.",
            exc,
        )
        return True


# --------------------------------------------------------------------------- #
def _open_browser_to_running_instance() -> None:
    """Wait briefly for the existing instance, then reopen its browser page."""
    import time

    for _ in range(50):  # ~5 seconds, covering a just-starting first instance
        try:
            with socket.create_connection(
                ("127.0.0.1", LOCAL_PORT), timeout=0.5
            ):
                break
        except OSError:
            time.sleep(0.1)
    try:
        webbrowser.open(LOCAL_URL)
    except Exception:  # pragma: no cover - browser open is best-effort
        pass


# --------------------------------------------------------------------------- #
# Console window (centralized terminal)
# --------------------------------------------------------------------------- #
def _set_console_title(text: str) -> None:
    """Put the running URL in the console title bar so it stays visible while
    logs scroll beneath it. No-op outside Windows / non-console builds."""
    if ctypes is None or not hasattr(ctypes, "WinDLL"):
        return
    try:
        ctypes.windll.kernel32.SetConsoleTitleW(text)
    except Exception:  # pragma: no cover - cosmetic
        pass


def _print_banner() -> None:
    """Print the 'Open at <URL>' banner once at the top of the terminal."""
    line = "=" * 60
    print(line, flush=True)
    print("  QuoteX is running", flush=True)
    print(f"  Open at: {LOCAL_URL}", flush=True)
    print("  Close this window to stop the app.", flush=True)
    print(line, flush=True)
    print("", flush=True)


# Keep a live reference so the GC never collects the ctypes callback (which
# would silently stop the close handler from firing).
_console_close_handler_ref = None


def _install_console_close_handler() -> None:
    """Make 'close the terminal window' immediately stop QuoteX.

    Windows delivers CTRL_CLOSE_EVENT on a separate thread when the user closes
    the console; Waitress blocks the main thread in serve() and ignores it, so
    the process would otherwise hang ~5 s until Windows force-terminates it
    (and may pop a 'force close' dialog). os._exit(0) here makes the close
    instant and clean. No-op outside Windows.
    """
    global _console_close_handler_ref
    if ctypes is None or not hasattr(ctypes, "WinDLL"):
        return
    try:
        HANDLER_ROUTINE = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
        CTRL_CLOSE_EVENT = 2

        def _handler(ctrl_type):  # noqa: ANN001 - ctypes callback signature
            if ctrl_type == CTRL_CLOSE_EVENT:
                os._exit(0)
            return False

        _console_close_handler_ref = HANDLER_ROUTINE(_handler)
        if not ctypes.windll.kernel32.SetConsoleCtrlHandler(
            _console_close_handler_ref, True
        ):
            log.warning("Could not install the console-close handler")
    except Exception as exc:  # pragma: no cover - defensive Windows fallback
        log.warning("Console-close handler setup failed: %s", exc)


# --------------------------------------------------------------------------- #
# Serving
# --------------------------------------------------------------------------- #
def _serve() -> None:
    try:
        from waitress import serve as waitress_serve
    except ImportError:
        raise SystemExit(
            "Waitress is not installed. Install it with: pip install waitress"
        )

    from django.core.wsgi import get_wsgi_application
    application = get_wsgi_application()

    # Console build only: persistent URL banner (title bar + a startup line),
    # live log streaming beneath it, and close-the-window-stops-the-app. The
    # windowed build runs in the background until ended from Task Manager.
    if not WINDOWED:
        _install_console_close_handler()
        _set_console_title(f"QuoteX - Open at {LOCAL_URL}")
        _print_banner()
    log.info("Starting QuoteX on %s", LOCAL_URL)
    _open_browser_later()
    threading.Thread(target=_cleanup_stale_runtimes, daemon=True).start()
    try:
        waitress_serve(application, host="127.0.0.1", port=LOCAL_PORT)
    except OSError:
        _fatal(
            f"QuoteX could not start because port {LOCAL_PORT} is already in use.\n\n"
            "Another copy of QuoteX may already be running. Close it (and any "
            "other program using that port) and try again. To use a different "
            "port, set QUOTEX_PORT in the .env file beside QuoteX.exe.",
        )


# --------------------------------------------------------------------------- #
# Fatal-error UX
# --------------------------------------------------------------------------- #
def _fatal(message: str) -> None:
    log.error(message)
    if WINDOWED and ctypes is not None:  # pragma: no cover - GUI only
        MB_ICONERROR = 0x10
        ctypes.windll.user32.MessageBoxW(0, message, "QuoteX", MB_ICONERROR)
    else:
        print(message, file=sys.stderr or None)  # type: ignore[arg-type]
    raise SystemExit(1)


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def _log_paths() -> None:
    """Log the frozen path resolution so any path mismatch is visible in the log."""
    import sys as _sys
    from django.conf import settings as _s
    from pathlib import Path as _P
    log.info("FROZEN=%s sys.executable=%s _MEIPASS=%s",
             FROZEN, _sys.executable, getattr(_sys, "_MEIPASS", None))
    log.info("BASE_DIR=%s", getattr(_s, "BASE_DIR", "?"))
    for name in ("STATIC_ROOT", "FRONTEND_DIST_DIR", "MEDIA_ROOT"):
        val = getattr(_s, name, None)
        try:
            exists = _P(str(val)).exists() if val is not None else False
        except Exception:
            exists = "?"
        log.info("%s=%s exists=%s", name, val, exists)
    _idx = _P(str(getattr(_s, "FRONTEND_DIST_DIR", ""))) / "index.html"
    log.info("frontend index.html=%s exists=%s", _idx, _idx.exists())


def main() -> int:
    argv = sys.argv[1:]
    management_mode = bool(argv and argv[0] == "manage")
    transfer_mode = bool(argv and argv[0] == "legacy-transfer")

    # A second normal launch should reopen the existing app, not attempt a
    # second server and show a confusing "port busy" error. Management commands
    # intentionally bypass the guard so an administrator can run commands while
    # the app is serving.
    if not management_mode and not transfer_mode and not _acquire_single_instance():
        log.info(
            "Another QuoteX instance is already running; "
            "reopening the browser and exiting."
        )
        _open_browser_to_running_instance()
        return 0

    _ensure_media_dir()
    _ensure_ai_key()
    _bootstrap_django()
    _log_paths()

    if management_mode:
        # A fresh install has no tables yet; `manage createsuperuser` must not
        # fail with "no such table: auth_user" before the app's first launch.
        _migrate()
        return _run_management(argv[1:])

    if transfer_mode:
        _migrate()
        from backend.services.legacy_transfer_app import main as transfer_main
        log.info("Starting Legacy Data Transfer UI")
        return transfer_main()

    _migrate()
    _serve()
    return 0


def _cli() -> None:
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:  # pragma: no cover - last-resort safety net
        tb = traceback.format_exc()
        try:
            log.critical("QuoteX crashed:\n%s", tb)
        except Exception:
            pass
        # Belt-and-suspenders: append the traceback to the log file in case the
        # stdout redirect landed in a StringIO sink (log file not writable).
        # Use append, never truncate — the startup log above is the context.
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(tb + "\n")
        except Exception:
            pass
        if WINDOWED and ctypes is not None:
            ctypes.windll.user32.MessageBoxW(
                0,
                "QuoteX hit an unexpected error and had to stop.\n\n"
                f"Details were written to:\n{LOG_FILE}",
                "QuoteX",
                0x10,
            )
        elif sys.stderr:
            print(tb, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    _cli()
