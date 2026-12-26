# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller build specification for QuoteX (Plan 4, Phase C).

Produces a single self-contained executable:

    dist/QuoteX/
        QuoteX.exe          <- launcher + bundled runtime (Python, libs,
                               frontend, static), unpacked to temp on launch
        db.sqlite3          <- created on first launch (beside the .exe)
        media/              <- created on first launch (beside the .exe)
        .env                <- seeded on first launch (AI key, beside the .exe)
        QuoteX.log          <- runtime log (beside the .exe)

Build with:  build_exe.ps1   (or)   pyinstaller QuoteX.spec --noconfirm

Frozen-mode path mapping (see main/settings.py):
    RUNTIME_DIR        = sys._MEIPASS                      (temp unpack dir)
    STATIC_ROOT        = RUNTIME_DIR / 'staticfiles'       (bundled below)
    FRONTEND_DIST_DIR  = RUNTIME_DIR / 'frontend_dist'     (bundled below)
    BASE_DIR           = folder holding QuoteX.exe          (writable, user data)
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_submodules,
    collect_data_files,
    collect_dynamic_libs,
)

# Project root (where this .spec lives).
ROOT = Path(SPECPATH).resolve()

hiddenimports = []
datas = []
binaries = []


def _safe_collect(pkg, kind="sub"):
    """Collect a package's submodules/data/libs, tolerating absences so a
    single missing optional dependency never breaks the whole build."""
    try:
        if kind == "sub":
            return collect_submodules(pkg)
        if kind == "data":
            return collect_data_files(pkg)
        if kind == "libs":
            return collect_dynamic_libs(pkg)
    except Exception:
        return []
    return []


# --------------------------------------------------------------------------- #
# Django + project packages: import every submodule so Django's dynamic
# loading (models, views, urls, middleware, management commands, migrations)
# survives the freeze.
# --------------------------------------------------------------------------- #
for pkg in [
    "django",
    "django.contrib",
    "main",
    "backend",
    "rest_framework",
    "corsheaders",
]:
    hiddenimports += _safe_collect(pkg)

# Django settings module is imported by path at runtime; make sure it's frozen.
hiddenimports += ["main.settings", "main.urls", "main.wsgi", "main.asgi"]

# The launcher imports the legacy-transfer Tkinter UI lazily; pin it explicitly
# so it is always frozen even if namespace-package walking misses it. The
# tkinter submodules form the UI (widgets, dialogs, message boxes) are pinned
# too so PyInstaller's tkinter hook ships _tkinter + the tcl/tk runtime data.
hiddenimports += [
    "backend.services.legacy_transfer_app",
    "tkinter",
    "tkinter.ttk",
    "tkinter.filedialog",
    "tkinter.messagebox",
]

# --------------------------------------------------------------------------- #
# Django admin + DRF templates and static assets (collect_data_files preserves
# the package-relative layout so APP_DIRS template loading still works frozen).
# --------------------------------------------------------------------------- #
for pkg in [
    "django.contrib.admin",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
]:
    datas += _safe_collect(pkg, "data")

# --------------------------------------------------------------------------- #
# Timezone data — Windows does not ship a system zoneinfo, so tzdata must be
# bundled for USE_TZ / timezone support to work.
# --------------------------------------------------------------------------- #
hiddenimports += _safe_collect("tzdata")
datas += _safe_collect("tzdata", "data")

# --------------------------------------------------------------------------- #
# The built React app + collected static (admin/DRF + frontend). In frozen mode
# these are served read-only from inside the runtime by main/frontend_views.py
# and the /static/ route.
# --------------------------------------------------------------------------- #
_frontend = ROOT / "frontend" / "dist"
if _frontend.is_dir():
    datas += [(str(_frontend), "frontend_dist")]
else:
    raise SystemExit(
        "frontend/dist not found. Run `npm run build` in frontend/ first."
    )

_static = ROOT / "staticfiles"
if _static.is_dir():
    datas += [(str(_static), "staticfiles")]
else:
    raise SystemExit(
        "staticfiles/ not found. Run "
        "`python manage.py collectstatic --noinput` first."
    )

# --------------------------------------------------------------------------- #
# Heavyweight dependencies that hide imports / data / native libs from static
# analysis. Collect submodules + data + dynamic libs so the bundle is complete.
# --------------------------------------------------------------------------- #
for pkg in [
    "cryptography",
    "cffi",
    "_cffi_backend",
    "PIL",
    "fitz",
    "pymupdf",
    "langchain",
    "langchain_core",
    "langchain_openai",
    "openai",
    "langchain_anthropic",
    "anthropic",
    "langchain_google_genai",
    "google.genai",
    "httpx",
    "httpcore",
    "pydantic",
    "pydantic_core",
    "arabic_reshaper",
    "bidi",
    "fonttools",
    "tinycss2",
    "cssselect2",
    "pydyf",
    "tinyhtml5",
    "pyphen",
    "weasyprint",
]:
    hiddenimports += _safe_collect(pkg)
    datas += _safe_collect(pkg, "data")

for pkg in ["cryptography", "cffi", "pymupdf", "fitz"]:
    binaries += _safe_collect(pkg, "libs")

# cryptography often needs its OpenSSL backend DLLs explicitly.
binaries += _safe_collect("cryptography.hazmat.bindings._openssl", "libs")

# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #
a = Analysis(
    [str(ROOT / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Dev-only / editor / test tooling never shipped.
        "pytest",
        "py.test",
        "coverage",
        "tqdm",
        "IPython",
        "jupyter",
        "notebook",
        # NOTE: tkinter is intentionally NOT excluded — the built-in
        # ``legacy-transfer`` Tkinter UI (backend/services/legacy_transfer_app)
        # needs it in the frozen build.
    ],
    noarchive=False,
)

# PyInstaller's Django hook automatically discovers files matching db.* next
# to manage.py. Those are user-owned databases, not application assets: the
# frozen app must use BASE_DIR/db.sqlite3 beside QuoteX.exe, never a copied
# database inside the bundle. Remove both the active DB and its backup from the
# collected data while keeping all code/schema migrations bundled.
_USER_DB_FILES = {
    str((ROOT / "db.sqlite3").resolve()).casefold(),
    str((ROOT / "db.sqlite3.bak").resolve()).casefold(),
}
a.datas = [
    item for item in a.datas
    if len(item) < 2
    or str(Path(item[1]).resolve()).casefold() not in _USER_DB_FILES
]

pyz = PYZ(a.pure)

# One-file mode: everything is packed into QuoteX.exe and unpacked to a temp
# folder (sys._MEIPASS) on each launch. User data still lives beside the .exe
# because BASE_DIR is anchored to sys.executable, not _MEIPASS.
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="QuoteX",
    # Windowed by default: no terminal; the server runs in the background and
    # logs to QuoteX.log. QUOTEX_CONSOLE=1 (build_exe.ps1 -DebugConsole) builds
    # a console variant showing the "Open at <URL>" banner + live logs.
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX triggers AV heuristics; disabled per the plan.
    console=os.environ.get("QUOTEX_CONSOLE") == "1",
    disable_windowed_traceback=False,
    target_arch=None,
    code_signing=False,
)
