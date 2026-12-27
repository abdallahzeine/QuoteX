# Packaging QuoteX as a Windows executable

This document covers how the QuoteX desktop build is produced, what the
shipped folder contains, the data story, the first-run experience, updates,
and the one rule that must never be broken: **the AI encryption key must never
change once any AI settings have been saved.**

---

## 1. Build it

From the project root (Windows, with [`uv`](https://docs.astral.sh/uv/) and Node
installed):

```powershell
.\build_exe.ps1                         # incremental build (rebuilds only what changed)
.\build_exe.ps1 -Clean                  # full clean rebuild (clears PyInstaller cache + stamps)
.\build_exe.ps1 -OutDir C:\path\to\out  # publish to a custom output folder
```

`build_exe.ps1` keeps its build state inside the git-ignored `.quotex-build/`
folder and hashes the real inputs (frontend sources/configs/lockfile, Python
sources/spec/`req.txt`/static inputs) before running:

1. **Isolated build venv (`.quotex-build/venv`, Python 3.12):** created and
   synced via `uv` from `req.txt` plus pinned `pyinstaller==6.22.0` whenever
   `req.txt` or the PyInstaller pin changes. The project's `.venv` is never
   touched.
2. **Frontend build (`frontend/` → `npm run build`):** runs only when frontend
   inputs changed. If *only* the frontend changed, `build_exe.ps1` skips
   `collectstatic` and PyInstaller and atomically replaces only
   `_internal/frontend_dist/`.
3. **Collect static (`manage.py collectstatic --noinput --clear`):** runs when
   static inputs or dependencies changed.
4. **PyInstaller (`QuoteX.spec`):** builds in one-directory mode into
   `.quotex-build/dist/`, reusing the persistent `.quotex-build/work/` cache on
   incremental Python rebuilds (`-Clean` clears the cache and passes `--clean`).
5. **Atomic publish:** stages `_internal` and `QuoteX.exe` beside the live
   output and swaps them in place, leaving `db.sqlite3`, `media/`, `.env`, and
   `QuoteX.log` untouched. A build stamp is written inside `_internal/` only
   after publish succeeds; if the stamp is missing/corrupt or the previous build
   failed/was interrupted, the next run performs a full rebuild.

When nothing changed since the last successful build, `build_exe.ps1` reports
that nothing changed and exits in under a second.

If the build surfaces a missing-module or missing-data error (most likely when
the dependency stack changes), edit `QuoteX.spec` and rebuild with `-Clean`. The
spec collects Django (via PyInstaller's Django hook, excluding unused contrib
apps and non-SQLite DB backends), `rest_framework` templates/assets,
`corsheaders`, `cryptography`, `PIL.Image`, `pymupdf`/`fitz`, `httpx`,
`pydantic`, `tzdata`, `tkinter` (for `legacy-transfer`), `frontend/dist`, and
`staticfiles`.

---

## 2. The shipped folder

```
QuoteX/
├── QuoteX.exe          launcher (console window: URL banner + live logs; mirrors to QuoteX.log)
├── _internal/          bundled, read-only runtime (Python, libs, frontend, static)
│   ├── frontend_dist/  built React app (served by Django)
│   └── staticfiles/    admin + DRF static assets
├── db.sqlite3          created on first launch (user-owned, beside the .exe)
├── media/              user uploads (created on first launch, beside the .exe)
├── .env                seeded on first launch (AI encryption key + port)
└── QuoteX.log          runtime log (beside the .exe)
```

**Why data lives beside the executable, not inside `_internal/`:** the data
must remain writable, must survive updates that replace only `QuoteX.exe` and
`_internal/`, and must be easy to back up by copying `db.sqlite3` + `media/`
(+ optionally `.env`).

The `QuoteX_0.2/` legacy folder is treated as **strictly read-only** reference
at all times (see `AGENT.md`). The legacy transfer tool opens its database with
the sqlite3 `?mode=ro` flag and never writes to it.

---

## 3. First run (new machine)

On a machine that has neither Python nor Node installed, double-click
`QuoteX.exe` (or a shortcut to it). On first launch the launcher opens its
console window and:

1. creates `media/` beside the `.exe`,
2. seeds `.env` with a freshly generated `AI_ENCRYPTION_KEY` (only if absent —
   it is **never** overwritten afterwards),
3. runs database migrations, creating a fresh `db.sqlite3`,
4. starts the embedded Waitress server on `http://127.0.0.1:8000/` and prints
   the `Open at: http://127.0.0.1:8000/` banner,
5. opens the default browser at that address.

Create an administrator login through the launcher's management mode:

```
QuoteX.exe manage createsuperuser
```

(For a friendlier first-run, a forced-change default account is an optional
follow-up; the management path is the documented baseline.)

---

## 4. First run (existing QuoteX 0.2 user)

1. Install the new folder and launch once so the database is created.
2. Launch the desktop transfer tool: `QuoteX.exe legacy-transfer` (the
   standalone Tkinter window; `python launcher.py legacy-transfer` in dev).
3. Point it at the old `QuoteX 0.2/QuoteX/db.sqlite3`. Only the database is
   transferred; media files such as company logos are not copied.
4. Click **Preview**, then **Import**.

The transfer runs entirely in-process (no HTTP API). It opens the old database
strictly read-only and writes only to the new schema, in dependency order,
rebuilding foreign keys so line items attach
to the newly created products/customers. It reports, per table, how many rows
were read, written, and skipped (and why). Re-running is safe:

- **Safe** mode (default) refuses to import if the new database already contains
  business data, so an accidental double-click can never wipe current data.
- **Replace** mode clears the business tables first (the admin user and AI
  settings are kept) and re-imports — deterministic on re-run.

Entities that only exist in the new schema (delivery notes, print presets,
document counters, AI settings) are left empty; they
are features the old version never had. Document numbering starts fresh from
its own counters.

The same logic is available as a CLI command for testing/automation:

```
python manage.py import_legacy --dry-run
python manage.py import_legacy            # safe default: refuse if data exists
python manage.py import_legacy --replace   # explicit: clear business data, then import
```

---

## 5. The AI encryption key — do not change it

Saved AI API keys are encrypted at rest with `AI_ENCRYPTION_KEY` (Fernet). The
key lives in `.env` beside the executable. The launcher generates one on first
run **only if it is missing** and never overwrites an existing one.

> If `AI_ENCRYPTION_KEY` is changed or deleted after AI settings have been
> saved, the stored values become permanently unreadable.

Back up `.env` together with `db.sqlite3` and `media/`.

---

## 6. Updates

To update QuoteX, replace only `QuoteX.exe` and `_internal/` with the new
build's versions. Leave `db.sqlite3`, `media/`, and `.env` in place. The
launcher runs migrations on every start, so a new build's schema changes apply
automatically against the existing database. This is precisely why the data was
kept external from the start.

---

## 7. Configuration & troubleshooting

- **Port:** set `QUOTEX_PORT` in `.env` (default `8000`). A busy port used by
  another program produces a friendly message and writes the details to
  `QuoteX.log`. If QuoteX is already running, launching `QuoteX.exe` again
  simply reopens the browser to the existing instance.
- **Console window & stopping the app:** the packaged build uses `console=True`
  so launching `QuoteX.exe` opens a dedicated terminal displaying the running
  URL banner and live logs (and management commands like
  `QuoteX.exe manage createsuperuser` print directly to the terminal). Closing
  the browser does not stop the local server; closing the QuoteX console window
  stops the app immediately.
- **Logs:** launcher startup details, resolved frozen paths, and errors are
  mirrored to `QuoteX.log` beside the executable so post-mortem diagnostics
  remain available after the console window closes.
- **Antivirus:** the one-directory layout (not one-file) and disabled UPX
  minimize false positives. Code signing is a deferred, optional follow-up.
- **Bundle size:** ~128 MB one-directory bundle (down from ~176 MB after
  replacing LangChain with a direct `httpx` client, isolating the build venv,
  and trimming unused PyInstaller collections). The largest remaining components
  are PyMuPDF (~38 MB), Django/DRF (~19 MB), Pillow (~11 MB), `QuoteX.exe`
  (~11 MB), Cryptography/OpenSSL (~17 MB), and the React/WASM frontend (~7 MB).

---

## 8. Acceptance checklist status

| Check | Status |
|---|---|
| Executable starts, browser opens, login works against local address | ✅ Verified (frozen build) |
| Deep frontend routes survive a page refresh | ✅ `/quotes/5/` → 200 |
| API protected; admin login redirects; admin static served | ✅ `/api/auth/me/` 403, `/admin/` 302, `/static/admin/...` 200 |
| Migrations auto-run; db/media/.env created beside the .exe | ✅ Verified on first launch |
| AI key seeded on first run, never overwritten | ✅ Verified |
| Legacy transfer read-only + byte-identical legacy DB | ✅ unit tests; `--dry-run` against real DB |
| Transfer refuses on double-run (Safe mode) / idempotent (Replace) | ✅ Unit-tested |
| Console window shows URL banner + live logs; `QuoteX.log` mirrors events | ✅ `console=True`, `QuoteX.log` |
| Clean-machine (no Python/Node) acceptance pass | ⏳ To run on a fresh OS image |
| Local antivirus scan passes | ⏳ To run on the target machine |
| Inno Setup installer / auto-update / tray / code signing | ⏸ Deferred (optional follow-ups) |
