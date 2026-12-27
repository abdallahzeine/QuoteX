# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller build specification for QuoteX.

Produces a one-directory layout that mirrors the proven 0.2 build:

    dist/QuoteX/
        QuoteX.exe          <- launcher (this Analysis entry point)
        _internal/          <- bundled runtime (Python, libs, frontend, static)
        db.sqlite3          <- created on first launch (beside the .exe)
        media/              <- created on first launch (beside the .exe)
        .env                <- seeded on first launch (AI key, beside the .exe)
        QuoteX.log          <- runtime log (beside the .exe)

Build with:  build_exe.ps1   (or)   pyinstaller QuoteX.spec --noconfirm

Frozen-mode path mapping (see main/settings.py):
    RUNTIME_DIR        = sys._MEIPASS                      (_internal)
    STATIC_ROOT        = RUNTIME_DIR / 'staticfiles'       (bundled below)
    FRONTEND_DIST_DIR  = RUNTIME_DIR / 'frontend_dist'     (bundled below)
    BASE_DIR           = folder holding QuoteX.exe          (writable, user data)
"""

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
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
# Project + Django app packages.
# PyInstaller's built-in hook-django.py handles Django itself and INSTALLED_APPS;
# here we explicitly pin dynamic modules (migrations, management commands, DRF,
# CORS, and lazy imports) so nothing is missed at runtime.
# --------------------------------------------------------------------------- #
for pkg in [
    "main",
    "backend.migrations",
    "backend.management",
    "rest_framework",
    "corsheaders",
]:
    hiddenimports += _safe_collect(pkg)

# Django settings / WSGI entry points loaded by string path at runtime.
hiddenimports += [
    "main.settings",
    "main.urls",
    "main.wsgi",
    "backend.apps",
    "backend.admin",
    "backend.models",
    "backend.urls",
]

# The launcher imports the legacy-transfer Tkinter UI lazily; pin it explicitly
# so it is always frozen even if namespace-package walking misses it. The
# tkinter submodules for the UI (widgets, dialogs, message boxes) are pinned
# too so PyInstaller's tkinter hook ships _tkinter + the tcl/tk runtime data.
hiddenimports += [
    "backend.services.legacy_transfer_app",
    "backend.services.legacy_import",
    "tkinter",
    "tkinter.ttk",
    "tkinter.filedialog",
    "tkinter.messagebox",
]

# DRF templates and static assets (Django admin/staticfiles data is already
# collected by PyInstaller's hook-django.py and by collectstatic below).
datas += _safe_collect("rest_framework", "data")

# Timezone data — Windows does not ship a system zoneinfo, so tzdata must be
# bundled for USE_TZ / timezone support. Pinning "tzdata" triggers
# _pyinstaller_hooks_contrib's hook-tzdata.py (submodules + zoneinfo data).
hiddenimports += ["tzdata"]

# Pillow (used lazily by Django's ImageField) — pinning PIL.Image triggers
# PyInstaller's hook-PIL.Image.py (ImagePlugin codecs) without pulling unused
# PIL.ImageFont / ImageCms / ImageTk extensions or .pyi stubs.
hiddenimports += ["PIL.Image"]

# PyMuPDF (imported lazily as `fitz` for PDF-to-PNG page rendering) — collect
# its Python modules and mupdfcpp64.dll, but NOT collect_data_files("pymupdf"),
# which only bundles unused C/C++ headers and static .lib files (mupdf-devel/).
hiddenimports += ["fitz", "pymupdf"]
binaries += _safe_collect("pymupdf", "libs")

# --------------------------------------------------------------------------- #
# The built React app + collected static (admin/DRF). In frozen mode these are
# served read-only from inside the runtime by main/frontend_views.py and /static/.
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
# Analysis
# --------------------------------------------------------------------------- #
# Contrib apps not listed in main.settings.INSTALLED_APPS, and DB backends not
# used by SQLite-only DATABASES.
_UNUSED_DJANGO_CONTRIB = (
    "flatpages",
    "gis",
    "humanize",
    "postgres",
    "redirects",
    "sitemaps",
    "syndication",
)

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
        # Unused ASGI entrypoint (Waitress serves WSGI only).
        "main.asgi",
        # Unused Django database backends (app uses sqlite3 only).
        "django.db.backends.mysql",
        "django.db.backends.oracle",
        "django.db.backends.postgresql",
        # Unused Django contrib apps (not in INSTALLED_APPS).
        *[f"django.contrib.{app}" for app in _UNUSED_DJANGO_CONTRIB],
        # NOTE: tkinter is intentionally NOT excluded — the built-in
        # ``legacy-transfer`` Tkinter UI (backend/services/legacy_transfer_app)
        # needs it in the frozen build.
    ],
    noarchive=False,
)

# 1. PyInstaller's Django hook automatically discovers files matching db.* next
#    to manage.py. Those are user-owned databases, not application assets: the
#    frozen app must use BASE_DIR/db.sqlite3 beside QuoteX.exe, never a copied
#    database inside _internal.
# 2. hook-django.py runs collect_all('django'), which adds data files for unused
#    contrib apps even when those modules are in `excludes`. Drop those unused
#    contrib data subtrees while keeping all INSTALLED_APPS data and migrations.
# 3. Drop .pyi typing stub files (never used at runtime).
_USER_DB_FILES = {
    str((ROOT / "db.sqlite3").resolve()).casefold(),
    str((ROOT / "db.sqlite3.bak").resolve()).casefold(),
}
_UNUSED_CONTRIB_PREFIXES = tuple(
    f"django/contrib/{app}/" for app in _UNUSED_DJANGO_CONTRIB
)
_UNUSED_DB_BACKEND_PREFIXES = (
    "django/db/backends/mysql/",
    "django/db/backends/oracle/",
    "django/db/backends/postgresql/",
)


def _keep_data(item):
    if len(item) < 2:
        return True
    dest = str(item[0]).replace("\\", "/").casefold()
    src = str(Path(item[1]).resolve()).casefold()
    if src in _USER_DB_FILES:
        return False
    if dest.endswith(".pyi") or dest.endswith(".po"):
        return False
    if dest.startswith(_UNUSED_CONTRIB_PREFIXES):
        return False
    if dest.startswith(_UNUSED_DB_BACKEND_PREFIXES):
        return False
    return True


a.datas = [item for item in a.datas if _keep_data(item)]

pyz = PYZ(a.pure)

# One-directory mode: an executable + a runtime folder (starts faster, far fewer
# AV false positives, and supports user data beside the .exe).
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="QuoteX",
    # debug=False keeps a normal launch. console=True opens a console window on
    # launch that shows the "Open at <URL>" banner + streaming logs and dies
    # with the app when the user closes it (QuoteX.log mirrors on disk too).
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX triggers AV heuristics; disabled per the plan.
    console=True,  # centralized terminal: banner + live logs, close-to-stop
    disable_windowed_traceback=False,
    target_arch=None,
    code_signing=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="QuoteX",
)
