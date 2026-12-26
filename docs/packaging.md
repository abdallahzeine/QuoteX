# Packaging QuoteX as a Windows executable

This document covers how the QuoteX desktop build is produced, what the
shipped folder contains, the data story, the first-run experience, updates,
and the one rule that must never be broken: **the AI encryption key must never
change once any AI settings have been saved.**

It implements Plan 4 (`docs/plans/04-export-exe.md`).

---

## 1. Build it

From the project root (Windows, with `.venv` and Node installed):

```powershell
.\build_exe.ps1                 # full build: frontend + collectstatic + PyInstaller
.\build_exe.ps1 -SkipFrontend  # reuse an existing frontend/dist build
```

`build_exe.ps1` does, in order:

1. `frontend/` → `npm run build` (produces `frontend/dist/`).
2. `python manage.py collectstatic --noinput` → `staticfiles/` (admin + DRF
   assets).
3. `python -m PyInstaller QuoteX.spec --noconfirm --clean` → `dist/QuoteX/`.

PyInstaller is a **build-only** dependency; install it with
`pip install pyinstaller`. Waitress is a runtime dependency and is listed in
`req.txt`.

If the build surfaces a missing-module or missing-data error (most likely the
first time the dependency stack changes), edit `QuoteX.spec`: add the package
to the appropriate `collect_submodules` / `collect_data_files` /
`collect_dynamic_libs` loop and rebuild. The spec already collects Django,
`cryptography`, `PIL`, `pymupdf`/`fitz`, `langchain*`, `pydantic`, the PDF
libraries, `tzdata`, admin/DRF data, the frontend build, and the collected
static.

---

## 2. The shipped folder

```
QuoteX/
├── QuoteX.exe          single file: launcher + bundled runtime (Python, libs,
│                       React build, static); windowed, logs to QuoteX.log
├── db.sqlite3          created on first launch (user-owned, beside the .exe)
├── media/              user uploads (created on first launch, beside the .exe)
├── .env                seeded on first launch (AI encryption key + port)
└── QuoteX.log          runtime log (beside the .exe)
```

On each launch `QuoteX.exe` unpacks its runtime to a temporary folder
(`sys._MEIPASS`) and removes it on exit; nothing user-owned is ever stored
there.

**Why data lives beside the executable, not inside the bundle:** the data
must remain writable, must survive updates that replace only `QuoteX.exe`,
and must be easy to back up by copying `db.sqlite3` + `media/`
(+ optionally `.env`).

The `QuoteX_0.2/` legacy folder is treated as **strictly read-only** reference
at all times (see `AGENT.md`). The legacy transfer tool opens its database with
the sqlite3 `?mode=ro` flag and never writes to it.

---

## 3. First run (new machine)

On a machine that has neither Python nor Node installed, double-click
`QuoteX.exe` (or a shortcut to it). On first launch the launcher:

1. creates `media/` beside the `.exe`,
2. seeds `.env` with a freshly generated `AI_ENCRYPTION_KEY` (only if absent —
   it is **never** overwritten afterwards),
3. runs database migrations, creating a fresh `db.sqlite3`,
4. starts the embedded Waitress server on `http://127.0.0.1:8000/`,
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
3. Point it at the old `QuoteX 0.2/QuoteX/db.sqlite3` (and, optionally, the old
   `QuoteX 0.2/QuoteX/media` folder so company logos are copied over).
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

Entities that only exist in the new schema (sales orders, delivery notes,
invoices, print presets, document counters, AI settings) are left empty; they
are features the old version never had. Document numbering starts fresh from
its own counters.

The same logic is available as a CLI command for testing/automation:

```
python manage.py import_legacy --dry-run --old-media QuoteX_0.2/QuoteX/media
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

To update QuoteX, replace only `QuoteX.exe` with the new build's version. Leave `db.sqlite3`, `media/`, and `.env` in place. The
launcher runs migrations on every start, so a new build's schema changes apply
automatically against the existing database. This is precisely why the data was
kept external from the start.

---

## 7. Configuration & troubleshooting

- **Port:** set `QUOTEX_PORT` in `.env` (default `8000`). A busy port used by
  another program produces a friendly message and writes the details to
  `QuoteX.log`. If QuoteX is already running, launching `QuoteX.exe` again
  simply reopens the browser to the existing instance.
- **Closing the browser:** closing the browser does not stop the local server;
  the `.exe` continues running in the background (no terminal window). Launch
  `QuoteX.exe` again to reopen the app in the browser; the login cookie
  survives the browser closing, so the same session comes back. To stop it
  completely, end `QuoteX.exe` in Task Manager (a tray icon remains a deferred
  follow-up).
- **Management commands:** `QuoteX.exe manage <command>` opens its own console
  window (migrations run first, so it works on a fresh install) and waits for
  Enter before closing.
- **Logs:** everything the launcher does is in `QuoteX.log` beside the
  executable, including the resolved frozen paths at startup (useful if a
  "blank page" report needs diagnosing).
- **Console build:** for debugging, `.\build_exe.ps1 -DebugConsole` builds a
  variant with a terminal showing the URL banner and live logs; closing that
  terminal stops the app.
- **Antivirus:** one-file executables are flagged more often than
  one-directory builds; disabled UPX helps. Code signing is a deferred,
  optional follow-up and the real fix if a scanner complains.
- **Startup time:** every launch (including a second click that only reopens
  the browser) first unpacks the runtime to temp, adding a few seconds.
- **Bundle size:** ~170 MB, a consequence of keeping the full LangChain stack.
  This is intentional and documented.

---

## 8. Acceptance checklist status

| Check | Status |
|---|---|
| Executable starts, browser opens, login works against local address | ✅ Verified (frozen build, port 8059) |
| Deep frontend routes survive a page refresh | ✅ `/quotes/5/` → 200 |
| API protected; admin login redirects; admin static served | ✅ `/api/auth/me/` 403, `/admin/` 302, `/static/admin/...` 200 |
| Migrations auto-run; db/media/.env created beside the .exe | ✅ Verified on first launch |
| AI key seeded on first run, never overwritten | ✅ Verified |
| Legacy transfer read-only + byte-identical legacy DB | ✅ unit tests; `--dry-run` against real DB |
| Transfer refuses on double-run (Safe mode) / idempotent (Replace) | ✅ Unit-tested |
| No console window in final build; log file captures events | ✅ `console=False`, `QuoteX.log` |
| Clean-machine (no Python/Node) acceptance pass | ⏳ To run on a fresh OS image |
| Local antivirus scan passes | ⏳ To run on the target machine |
| Inno Setup installer / auto-update / tray / code signing | ⏸ Deferred (optional follow-ups) |
