# QuoteX: Architecture and Operations

Project-level reference: how QuoteX is structured, configured, run, and packaged.
Written against the working tree on 2026-11-10, including the uncommitted changes to
`launcher.py`, `main/settings.py`, `QuoteX.spec`, `build_exe.ps1`, and `docs/packaging.md`.
Feature internals are in the backend and frontend docs. The index is [README.md](README.md).

---

## 1. System overview

QuoteX is a business app for quotes, sales orders, delivery notes, invoices, products,
customers, companies, and tax profiles, with AI-assisted product import. It runs on one
Windows PC.

- **Backend:** Django 5.2.3 with Django REST Framework, one SQLite database, and session
  authentication. The Django project package is `main/`. The application is `backend/`.
- **Frontend:** a React 19 + TypeScript single-page app built with Vite 8. It uses Tailwind 4,
  daisyUI 5, React Router 7, axios, and pdfjs-dist. It calls the API with relative `/api/...`
  paths, so it always talks to its own origin.
- **Two run modes:**
  - **Development:** two processes. `manage.py runserver` serves the API on port 8000. The Vite
    dev server (`npm run dev`) serves the SPA on port 5173 and proxies `/api`, `/admin`,
    `/static`, and `/media` to port 8000.
  - **Packaged (Windows):** one process. `QuoteX.exe` runs the Waitress WSGI server on
    `127.0.0.1:8000`. That server serves the API, the admin, uploads, collected static files,
    and the built SPA from one origin, and opens the default browser.

### 1.1 Architecture diagram

```mermaid
flowchart TB
    subgraph PC["Windows PC"]
        subgraph BR["Browser"]
            SPA["React SPA<br/>built by Vite into frontend/dist"]
        end
        subgraph PROC["QuoteX process: QuoteX.exe or python launcher.py"]
            LAUNCH["launcher.py<br/>single-instance guard, .env, migrate, open browser"]
            WAIT["Waitress WSGI<br/>127.0.0.1:QUOTEX_PORT (default 8000)"]
            subgraph DJ["Django: main.settings and main/urls.py"]
                API["/api/* via backend.urls<br/>DRF + session auth"]
                ADM["/admin/"]
                MED["/media/* uploads"]
                STA["/static/* collected assets"]
                SPAV["catch-all serve_frontend<br/>real file or index.html"]
            end
        end
        DB[("db.sqlite3<br/>BASE_DIR")]
        MEDIA[("media/<br/>BASE_DIR")]
        ENVF[(".env<br/>BASE_DIR: AI key, QUOTEX_PORT")]
        LOGF[("QuoteX.log<br/>BASE_DIR")]
        BUNDLE[("_MEIPASS temp unpack:<br/>frontend_dist, staticfiles")]
    end
    LLM["OpenAI-compatible endpoint<br/>base URL set in AI settings"]
    CDN["cdn.plot.ly<br/>plotly.js loaded by dashboard"]

    SPA -- "same-origin HTTP" --> WAIT
    LAUNCH --> WAIT
    WAIT --> API
    WAIT --> ADM
    WAIT --> MED
    WAIT --> STA
    WAIT --> SPAV
    API --> DB
    ADM --> DB
    LAUNCH --> DB
    API --> MEDIA
    MED --> MEDIA
    SPAV --> BUNDLE
    STA --> BUNDLE
    LAUNCH --> ENVF
    LAUNCH --> LOGF
    API -. "AI product import" .-> LLM
    SPA -. "loads script at runtime" .-> CDN
```

### 1.2 Development topology

```mermaid
flowchart LR
    B["Browser<br/>http://localhost:5173"] --> V["Vite dev server :5173<br/>serves SPA and HMR"]
    V -- "proxies /api, /admin, /static, /media" --> D["manage.py runserver :8000<br/>DEBUG on by default"]
    D --> DB[("db.sqlite3")]
    D --> M[("media/")]
```

### 1.3 Build pipeline

```mermaid
flowchart LR
    A["build_exe.ps1 step 2<br/>npm run build"] --> FD["frontend/dist"]
    B["build_exe.ps1 step 3<br/>manage.py collectstatic"] --> SF["staticfiles/"]
    FD --> SPEC["step 4: PyInstaller<br/>QuoteX.spec, one-file"]
    SF --> SPEC
    SPEC --> STG[".quotex-build-dist/QuoteX.exe<br/>staging"]
    STG --> OUT["step 5: copy only the exe to<br/>dist/QuoteX/QuoteX.exe"]
```

---

## 2. Repository layout

```
QuoteX/
├── AGENT.md                 Agent rules. Never modify, move, or delete QuoteX_0.2/.
├── QuoteX.spec              PyInstaller spec: one-file build of launcher.py (tracked despite *.spec ignore)
├── build_exe.ps1            Build pipeline: frontend build, collectstatic, PyInstaller, copy exe to dist/
├── launcher.py              Entry point for QuoteX.exe. Also runs in dev as `python launcher.py`.
├── manage.py                Django CLI. Sets DJANGO_SETTINGS_MODULE=main.settings.
├── run.ps1                  Dev helper. Opens two PowerShell windows: runserver :8000 and Vite :5173.
├── req.txt                  Pinned Python dependencies. pyinstaller is commented out (build-only).
├── .gitignore               Ignores venv, DB, media, staticfiles, dist, .env, logs, *.bak, and more.
├── main/                    Django project package
│   ├── settings.py          All configuration: paths, frozen-mode branch, DB, DRF, CORS, AI key
│   ├── urls.py              Root URLconf: admin, /api (backend.urls), /media, /static, SPA fallback
│   ├── frontend_views.py    serve_frontend: JSON 404 for unknown api/ paths, real files from the
│   │                        SPA build, else index.html
│   ├── wsgi.py              WSGI entry (used by runserver through WSGI_APPLICATION)
│   ├── asgi.py              ASGI entry (no launch path in this repo uses it)
│   └── __init__.py          Empty
├── backend/                 Django app "backend". Models, DRF views, forms, services, tests. See backend docs.
│   ├── models.py            Domain models
│   ├── views/               api_*_views.py modules, one per API area: thin DRF adapters over
│   │                        services/ and payloads/; _request.py reads request bodies
│   ├── services/            Business operations, one module per domain (SERVICE_API_VERSION 1,
│   │                        domains exposed lazily), plus legacy_import.py and
│   │                        legacy_transfer_app.py (QuoteX 0.2 data transfer, never exposed)
│   ├── payloads/            Model-to-dict response builders shared by the API and the agent
│   ├── api_errors.py        DRF exception handler: service errors to HTTP responses
│   ├── forms/               Form classes per domain
│   ├── froms.py             Re-export shim kept for older imports (sic)
│   ├── print_presets/       Print preset schema, defaults, validation
│   ├── management/commands/ import_legacy, populate_data
│   ├── migrations/          42 migration files (0001 to 0041)
│   ├── ai_crypto.py         Fernet encryption for stored AI API keys
│   ├── vlm_extract.py       LangChain ChatOpenAI call for image-based product extraction
│   └── tests*.py            Django test modules (discovered by `manage.py test`)
├── frontend/                React + TypeScript + Vite SPA. See frontend docs.
│   ├── src/                 App, main, api/, auth/, components/, features/, pages/, shared/, test/
│   ├── public/logo/         Static logo assets
│   ├── dist/                Build output (gitignored). Served by Django and bundled into the exe.
│   ├── package.json         npm scripts: dev, build (tsc -b && vite build), lint, test
│   ├── vite.config.ts       Dev proxy to 127.0.0.1:8000 for /api, /admin, /static, /media
│   └── README.md            The app's README. The only README.md besides docs/code/README.md (section 9.8).
├── docs/
│   ├── packaging.md         How the exe is built, shipped, and updated
│   ├── USER_MANUAL.md       End-user manual for QuoteX.exe (untracked at snapshot)
│   ├── plans/               01 sales order, 02 delivery note, 03 invoice, 04 exe packaging
│   └── code/                This documentation set
├── db.sqlite3               Dev database (gitignored)
├── db.sqlite3.bak           Backup copy of the dev database (gitignored)
├── media/                   Dev uploads, for example company_logos/ (gitignored)
├── staticfiles/             collectstatic output: admin and DRF assets (gitignored)
├── dist/QuoteX/QuoteX.exe   Build output (gitignored)
├── .venv/                   Local Python 3.12 virtualenv (gitignored)
├── .pi-subagents/           Subagent run artifacts committed to git. Not application code.
├── nul                      Stray file from a Windows redirect. Safe to delete (section 9.8).
└── __pycache__/             Bytecode cache (gitignored)
```

There is no `README.md` at the repo root. It was deleted in commit `c584e50`.

---

## 3. Request routing (main/urls.py)

Routes are matched top to bottom. The catch-all goes last so deep links survive a refresh.

| Order | Pattern | Handler | Notes |
|---|---|---|---|
| 1 | `admin/` | Django admin | Django's own session login and templates |
| 2 | `''` (includes `backend.urls`) | `/api/...` views | DRF. `/api/auth/login/`, `/api/auth/logout/`, `/api/auth/me/` are defined directly in `backend/urls.py`. |
| 3 | `media/<path>` | `django.views.static.serve` on `MEDIA_ROOT` | Always mounted. No authentication check. |
| 4a | DEBUG on: `static(STATIC_URL)` | Helper with no `document_root` | Broken if it is ever reached. See section 9.3. |
| 4b | DEBUG off: `static/<path>` | `serve` on `STATIC_ROOT` | Serves collected admin and DRF assets in the frozen build |
| 5 | `''` and `<path:catch>` | `frontend_views.serve_frontend` | Serves a real file under `FRONTEND_DIST_DIR`. Otherwise returns `index.html`. Blocks path traversal. Returns 404 if the build folder is missing. |

Real files served by `serve_frontend` get `Cache-Control: public, max-age=31536000, immutable`.
`index.html` gets no `Cache-Control` header.

Because `serve_frontend` is the catch-all, any unmatched `/api/...` or `/assets/...` path
returns the SPA's `index.html` with HTTP 200. Section 9.2 has details.

`main/wsgi.py` is used by `runserver` through `WSGI_APPLICATION`. The launcher calls
`django.core.wsgi.get_wsgi_application()` directly.

---

## 4. Settings reference (main/settings.py)

### 4.1 Mode and paths

| Name | Dev (`sys.frozen` is False) | Frozen (PyInstaller one-file) | Notes |
|---|---|---|---|
| `FROZEN` | `False` | `True` | From `getattr(sys, "frozen", False)` |
| `BASE_DIR` | Project root | Folder that contains `QuoteX.exe` | Writable user data lives here: DB, `media/`, `.env`, `QuoteX.log` |
| `RUNTIME_DIR` | Same as `BASE_DIR` | `sys._MEIPASS` (temp unpack folder) | Holds bundled read-only assets |

`.env` loading:

- **Frozen:** `load_dotenv(BASE_DIR / ".env")`, if the file exists.
- **Dev:** `load_dotenv()` with no path. python-dotenv searches upward starting from the `main/` folder
  and keeps going to the drive root. The first `.env` it finds is loaded, so a `.env` in a parent
  folder applies when the project has none.
- In both modes, variables already set in the process environment win over `.env` values
  (python-dotenv default, `override=False`).

### 4.2 Secrets, debug, hosts, port

| Setting | Dev | Frozen | Notes |
|---|---|---|---|
| `SECRET_KEY` | `SECRET_KEY` env var, else a hard-coded `django-insecure-...` literal | Same | The fallback literal is committed in source. See section 9.1. |
| `LOCAL_PORT` | `int(QUOTEX_PORT)`, default `8000` | Same | Port for the embedded server and the CORS and CSRF origins |
| `LOCAL_URL` | `http://127.0.0.1:<port>` | Same | No trailing slash. The launcher's own URL has one. |
| `DEBUG` | `DJANGO_DEBUG` env var, default `"1"`. Only `1`, `true`, or `yes` (case-insensitive) turns it on. | Always `False` | |
| `ALLOWED_HOSTS` | Comma-separated `DJANGO_ALLOWED_HOSTS` (default empty) | `["127.0.0.1", "localhost"]` | With DEBUG on and an empty list, Django's own localhost defaults apply |

### 4.3 Apps, DRF, middleware, templates

- **INSTALLED_APPS:** `django.contrib.admin`, `auth`, `contenttypes`, `sessions`, `messages`,
  `staticfiles`, `backend`, `rest_framework`, `corsheaders`.
- **REST_FRAMEWORK:** only `SessionAuthentication`. Default permission is `IsAuthenticated`.
  There is no token auth. Views that need anonymous access must override the permission.
- **MIDDLEWARE (in order):** SecurityMiddleware, SessionMiddleware, CorsMiddleware,
  CommonMiddleware, CsrfViewMiddleware, AuthenticationMiddleware, MessageMiddleware,
  XFrameOptionsMiddleware.
- **ROOT_URLCONF:** `main.urls`. **WSGI_APPLICATION:** `main.wsgi.application`.
- **TEMPLATES:** Django template engine, `APP_DIRS: True`, no extra `DIRS`. Context processors:
  debug, request, auth, messages.

### 4.4 CORS and CSRF

| Setting | Dev | Frozen |
|---|---|---|
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173`, `http://127.0.0.1:5173`, and `LOCAL_URL` unless the port is 5173 | `[LOCAL_URL]` |
| `CSRF_TRUSTED_ORIGINS` | Same list as CORS | `[LOCAL_URL]` |
| `CORS_ALLOW_CREDENTIALS` | `True` | `True` |

The dev origins let the Vite dev origin pass CSRF and CORS checks. The frozen build is
same-origin, so it only needs its own URL.

### 4.5 Database, auth, i18n

- **DATABASES:** SQLite, `NAME = BASE_DIR / "db.sqlite3"`. There is no environment override.
  The frozen build puts it beside the exe.
- **AUTH_PASSWORD_VALIDATORS:** Django's four standard validators (user attribute
  similarity, minimum length, common passwords, numeric-only).
- **LANGUAGE_CODE** `en-us`. **TIME_ZONE** `UTC`. **USE_I18N** `True`. **USE_TZ** `True`.
- **DEFAULT_AUTO_FIELD:** `BigAutoField`.

### 4.6 Static, frontend build, media

| Setting | Dev | Frozen | Notes |
|---|---|---|---|
| `STATIC_URL` | `static/` | Same | |
| `STATIC_ROOT` | `BASE_DIR/staticfiles` | `RUNTIME_DIR/staticfiles` | Filled by `manage.py collectstatic` (admin, DRF, app static). There is no `STATICFILES_DIRS`, so the React build is not included. |
| `FRONTEND_DIST_DIR` | `BASE_DIR/frontend/dist` | `RUNTIME_DIR/frontend_dist` | Built SPA that `serve_frontend` reads |
| `MEDIA_URL` | `/media/` | Same | |
| `MEDIA_ROOT` | `BASE_DIR/media` | `BASE_DIR/media` | Always user-owned and writable, beside the exe when frozen |

### 4.7 AI settings

- **`AI_ENCRYPTION_KEY`** (env, default empty). A Fernet key that encrypts saved AI API keys
  (`backend/ai_crypto.py`). Resolution order:
  1. If set, that key is used. It is not validated at startup. A malformed key makes encryption
     raise `ValueError` on save, and makes decryption return blank.
  2. If empty and DEBUG is on, the key is derived from `SECRET_KEY` with SHA-256 and base64.
  3. If empty and DEBUG is off, `ImproperlyConfigured` is raised.

  The frozen launcher always seeds the key into `.env`, so step 3 never happens in the
  packaged app.
- **`AI_ALLOW_PRIVATE_BASE_URLS`** (env, default off). When off, the AI base URL's host must
  resolve to public IP addresses. When DEBUG is off, the base URL must use HTTPS. Embedded
  credentials are always rejected. These checks live in `backend/views/api_ai_settings_views.py`.

### 4.8 Environment variables

| Variable | Read by | Default | Purpose |
|---|---|---|---|
| `SECRET_KEY` | `main/settings.py` | Hard-coded literal | Django secret. Also the dev source for the derived AI key. |
| `QUOTEX_PORT` | `main/settings.py`, `launcher.py` | `8000` | Port for Waitress and the CORS and CSRF origin. See section 9.5. |
| `DJANGO_DEBUG` | `main/settings.py` (dev only) | `1` | DEBUG switch. Frozen is always off. |
| `DJANGO_ALLOWED_HOSTS` | `main/settings.py` (dev only) | empty | Comma-separated Host allow-list |
| `AI_ENCRYPTION_KEY` | `main/settings.py`, `launcher.py` | empty (launcher seeds it when frozen) | Fernet key for saved AI API keys |
| `AI_ALLOW_PRIVATE_BASE_URLS` | `main/settings.py` | off | Allows non-public AI endpoint addresses |
| `QUOTEX_LEGACY_DB` | `backend/services/legacy_import.py` | unset | Overrides the QuoteX 0.2 database path. It is checked first. |
| `DJANGO_SETTINGS_MODULE` | `manage.py`, `asgi.py`, `wsgi.py`, `launcher.py`, `legacy_transfer_app.py` | `main.settings` | Set with `setdefault` |
| `QUOTEX_CONSOLE` | `QuoteX.spec` (build time) | unset | `1` builds the console variant. Set by `build_exe.ps1 -DebugConsole`. |
| `DISTUTILS_USE_SDK` | `build_exe.ps1` (build time) | set to `true` | Quiets build noise |

The frontend reads no environment variables. Nothing in `frontend/src` uses `import.meta.env`,
and the API client uses relative `/api/...` paths.

### 4.9 Settings that are not configured

These use Django defaults: `LOGGING`, `EMAIL_*`, `CACHES` (local memory), `STORAGES`,
`STATICFILES_DIRS`, and all `SECURE_*` and HTTPS cookie flags. Sessions use the database
backend. The login view sets a 14-day expiry when "remember me" is ticked. Otherwise the
session ends with the browser (`backend/views/api_auth_views.py`).

---

## 5. Development setup

### 5.1 Prerequisites

- Windows with PowerShell. The helper scripts are PowerShell.
- Python 3.12. The existing `.venv` is CPython 3.12.13, made with `uv`. No `.python-version`
  is committed.
- Node.js with npm. `frontend/package.json` does not pin an engine version.

### 5.2 Install

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r req.txt

cd frontend
npm install
cd ..
```

Add `pip install pyinstaller` only if you plan to build the exe. `req.txt` comments it out.

### 5.3 Database and login

```powershell
python manage.py migrate
python manage.py createsuperuser
```

Optional sample data:

```powershell
python manage.py populate_data --clear
```

`populate_data` defaults to 5 companies, 25 customers, 50 products, and 30 quotes. Override
them with `--companies`, `--customers`, `--products`, and `--quotes`.

Optional import of QuoteX 0.2 data:

```powershell
python manage.py import_legacy --dry-run      # report only
python manage.py import_legacy                # refuses if the new DB already has business data
python manage.py import_legacy --replace      # clears business tables first, keeps users and AI settings
```

`import_legacy` takes `--old-db <path>`. Without it, the default is the first existing path in
this order: `QUOTEX_LEGACY_DB`, `<project>/QuoteX_0.2/QuoteX/db.sqlite3`,
`~/Desktop/QuoteX_0.2/QuoteX/db.sqlite3`, `~/QuoteX_0.2/QuoteX/db.sqlite3`. The old database
is opened read-only (`?mode=ro`). `--no-clear` is a deprecated alias for the default refuse mode.
If no candidate exists, the command fails with `OLD database not found`.

### 5.4 Run

Option A, the helper script:

```powershell
.\run.ps1
```

It opens two PowerShell windows: `python manage.py runserver` (port 8000) and `npm run dev`
(port 5173). It does not run migrations.

Option B, manually in two terminals:

```powershell
python manage.py runserver        # API and admin on http://127.0.0.1:8000
cd frontend; npm run dev          # the app on http://localhost:5173 (proxies to 8000)
```

Use `http://localhost:5173` for development. Django's `http://127.0.0.1:8000/` serves the
SPA only when `frontend/dist` exists, so run `npm run build` first.

Launcher mode, closer to the packaged app:

```powershell
cd frontend; npm run build; cd ..
python launcher.py                 # migrates, serves on 127.0.0.1:8000, opens browser
python launcher.py manage createsuperuser
python launcher.py legacy-transfer # Tkinter transfer window
```

Read section 9.3 before using `launcher.py` for admin work in dev. `/static/` breaks in that
mode.

### 5.5 Tests and checks

```powershell
python manage.py test           # backend, Django test runner (tests*.py)
cd frontend
npm test                        # Vitest (jsdom)
npm run lint                    # ESLint
npm run build                   # tsc -b && vite build (typecheck + bundle)
```

---

## 6. Launcher behavior (launcher.py)

`launcher.py` is both the exe entry point and a dev script. Most behavior is gated by
`FROZEN`, which is `sys.frozen`. The table at the end of this section lists the differences.

### 6.1 Modes

| Command | Behavior |
|---|---|
| `QuoteX.exe` or `python launcher.py` | Serve the app (startup sequence below) |
| `... manage <django-command> [args]` | Creates `media/`, seeds the AI key (frozen), bootstraps Django, migrates, then runs the Django command. Skips the single-instance guard. In a windowed exe it opens its own console and waits for Enter before closing. |
| `... legacy-transfer` | Migrate, then open the Tkinter transfer window (`backend.services.legacy_transfer_app.main`) |

### 6.2 Startup sequence (serve mode)

1. **Path anchoring.** `BASE_DIR` is the exe's folder (frozen) or the project root (dev).
   `MEDIA_DIR`, `ENV_FILE`, and `LOG_FILE` are derived from it. Frozen mode loads `.env` now, so
   `QUOTEX_PORT` is read from it.
2. **Windowed stdio.** A windowed exe has no console. `stdout` and `stderr` are redirected to
   `QuoteX.log` (append mode) before anything else runs.
3. **Single-instance guard** (frozen, serve mode only). A named mutex, `Local\QuoteX-SingleInstance`,
   is created. If it already exists, the launcher waits up to about 5 seconds for the port,
   opens the browser to the running instance, and exits with code 0.
4. **Media folder.** `BASE_DIR/media` is created if missing.
5. **AI key** (frozen only). Reads `AI_ENCRYPTION_KEY` from `.env`. If it is present, the key is
   kept and added to the process environment only if that variable is not already set. If it is
   missing, a new Fernet key is generated and written with python-dotenv's `set_key`, which creates
   `.env` when it does not exist. A key already in `.env` is never overwritten. If `.env` has no
   key but the process environment does, the generated key replaces the environment value for this
   run. If the write fails, a warning is logged and the key lives only in memory, but the
   "Generated ..." line is logged anyway.
6. **Django bootstrap.** `DJANGO_SETTINGS_MODULE=main.settings`, then `django.setup()`.
7. **Path log.** Writes the resolved `FROZEN`, `_MEIPASS`, `BASE_DIR`, `STATIC_ROOT`,
   `FRONTEND_DIST_DIR`, `MEDIA_ROOT`, and whether `index.html` exists. This is the first place
   to look for a blank-page report.
8. **Migrate.** `call_command("migrate", interactive=False)`. This runs on every launch.
9. **Serve.** `_serve()` gets the WSGI application and does the following.
   - Any non-windowed run (a console build or `python launcher.py` in dev): installs a
     CTRL_CLOSE handler that calls `os._exit(0)`, sets the console title to the URL, and prints a
     banner. Closing the terminal stops the server.
   - Logs "Starting QuoteX on ...".
   - Starts a daemon thread that waits for the port and then calls `webbrowser.open`.
   - Starts a daemon thread that removes stale `_MEI*` runtimes (below).
   - Calls `waitress.serve(app, host="127.0.0.1", port=LOCAL_PORT)`. This blocks.
10. **Port in use.** If the bind raises `OSError`, the launcher reports it. In a windowed build
    that is a message box. Otherwise it prints to stderr. Then it exits with code 1.

### 6.3 Ports and browser

- The server binds to `127.0.0.1` only, on `QUOTEX_PORT` (default `8000`).
- The browser opens `http://127.0.0.1:<port>/`. The opener thread polls the port up to 50 times,
  0.1 s apart, then opens the browser whether or not the port answered.

### 6.4 Data directories

- **Frozen:** `db.sqlite3`, `media/`, `.env`, and `QuoteX.log` all sit beside `QuoteX.exe`.
  The runtime is unpacked to `%TEMP%\_MEI<random>` on each launch.
- **Dev:** `db.sqlite3` and `media/` are in the project root. The launcher does not write
  `.env`. Logs go to the console, except that a crash traceback is also appended to `QuoteX.log`.

### 6.5 Errors and cleanup

- `_fatal()` shows a message box when windowed, or prints to stderr otherwise. It exits with code 1.
- Any unhandled exception goes through `_cli()`. The traceback is logged and appended to
  `QuoteX.log`. A windowed build shows a message box that points to the log.
- Stale runtimes (frozen only): on serve start, a background thread looks at `%TEMP%` for other
  `_MEI*` folders that contain `frontend_dist`. It renames each one to `*.stale` and deletes it. Folders that
  are already `*.stale` are deleted directly. Rename failures are skipped, which protects folders
  still in use. This clears runtimes left behind when QuoteX was killed from Task Manager.

### 6.6 Frozen versus dev, summary

| Feature | Frozen (QuoteX.exe) | Dev (`python launcher.py`) |
|---|---|---|
| Window | Windowed by default. `QUOTEX_CONSOLE=1` builds a console variant. | Console |
| Single-instance mutex | Yes (serve mode) | No. A second run fails on the port. |
| `.env` loaded before `QUOTEX_PORT` is read | Yes | No (see section 9.5) |
| AI key seeded into `.env` | Yes | No |
| Log file | `QuoteX.log` beside the exe | Console (plus crash appends) |
| DEBUG | Off | On by default |

---

## 7. Build and packaging

### 7.1 build_exe.ps1

Run from the project root in PowerShell.

| Flag | Effect |
|---|---|
| (none) | Full build |
| `-SkipFrontend` | Reuses the existing `frontend/dist` |
| `-SkipCollectStatic` | Reuses the existing `staticfiles/` |
| `-DebugConsole` | Sets `QUOTEX_CONSOLE=1` and builds the console variant |

Steps:

1. **Verify Python.** Uses `.venv\Scripts\python.exe` if it exists, otherwise `python` on PATH.
   Imports `waitress` and `PyInstaller`. Fails with an error if either is missing.
2. **Frontend.** In `frontend/`, runs `npm install` if `node_modules` is missing, then `npm run build`.
   A TypeScript error in `tsc -b` fails the build.
3. **Collect static.** `manage.py collectstatic --noinput` writes `staticfiles/`.
4. **PyInstaller.** Refuses to run if a `QuoteX` process is running, since the exe would be
   locked. Sets `DISTUTILS_USE_SDK=true`. Deletes `.quotex-build-dist/` and `.quotex-build-work/`.
   Runs `<python> -m PyInstaller QuoteX.spec --noconfirm --clean --distpath .quotex-build-dist --workpath .quotex-build-work`, where `<python>` is the step 1 interpreter. The two build paths are absolute, under the project root.
5. **Publish.** Copies only `QuoteX.exe` into `dist/QuoteX/`. Removes an `_internal/` folder
   there if one is left from an older one-directory build. Deletes the staging folders and
   prints the summary.

### 7.2 QuoteX.spec

The spec builds a **one-file** exe from `launcher.py`. There is no COLLECT step, so the output is
a single `QuoteX.exe`.

- **EXE:** name `QuoteX`, `upx=False`, `strip=False`, `debug=False`. Windowed unless
  `QUOTEX_CONSOLE` is `1`. No `icon=` is set, so the exe has PyInstaller's default icon.
- **Analysis:** `pathex` is the project root. `excludes` holds the dev-only packages listed below.
- **Hidden imports, Django and project:** `collect_submodules` for `django`, `django.contrib`,
  `main`, `backend`, `rest_framework`, and `corsheaders`. Plus explicit `main.settings`,
  `main.urls`, `main.wsgi`, `main.asgi`.
- **Hidden imports, transfer UI:** `backend.services.legacy_transfer_app`, `tkinter`,
  `tkinter.ttk`, `tkinter.filedialog`, `tkinter.messagebox`. `tkinter` is deliberately not excluded.
- **Data files:** `django.contrib.admin`, `django.contrib.staticfiles`, `rest_framework`,
  `corsheaders` data. `tzdata`, because Windows has no zoneinfo. `frontend/dist` goes to
  `frontend_dist/`. `staticfiles/` goes to `staticfiles/`. The spec raises `SystemExit` if either
  folder is missing.
- **Heavy packages (collected tolerantly):** `cryptography`, `cffi`, `_cffi_backend`, `PIL`,
  `fitz`, `pymupdf`, `langchain`, `langchain_core`, `langchain_openai`, `openai`, `httpx`,
  `httpcore`, `pydantic`, `pydantic_core`, `arabic_reshaper`, `bidi`, `fonttools`, `tinycss2`,
  `cssselect2`, `pydyf`, `tinyhtml5`, `pyphen`, `weasyprint`. Dynamic libraries come from
  `cryptography`, `cffi`, `pymupdf`, and `fitz`. The OpenSSL bindings are collected too.
  `_safe_collect` swallows any error, so a missing package is silent.
- **Excludes:** `pytest`, `py.test`, `coverage`, `tqdm`, `IPython`, `jupyter`, `notebook`.
- **User data removed from the bundle:** the spec drops `db.sqlite3` and `db.sqlite3.bak` from the
  collected data, so a copy of the dev DB is never bundled.

### 7.3 Output layout

Build output:

```
dist/QuoteX/
└── QuoteX.exe      about 79 MB in the current build
```

Created beside the exe on first run: `db.sqlite3`, `media/`, `.env` (holds the seeded AI key), and
`QuoteX.log`.

Per launch: the one-file bootloader unpacks the Python runtime, libraries, `frontend_dist/`, and
`staticfiles/` to `%TEMP%\_MEI<random>`. It removes that folder on a normal exit. A forced kill
can leave it behind, and section 6.5 explains the cleanup.

---

## 8. Dependencies (req.txt)

`req.txt` pins 71 packages. Most are exact pins. `cryptography`, `langchain-core`,
`langchain-openai`, and `pymupdf` use lower bounds. The table below sorts them by whether project
code imports them. Import evidence was checked by grepping the project's Python files.

### 8.1 Used directly by project code

| Package (pin) | Used for | Where |
|---|---|---|
| `django==5.2.3` | Web framework, ORM, admin, sessions, migrations, staticfiles | `main/`, `backend/` |
| `djangorestframework==3.17.1` | JSON API views, session authentication, permission classes | `backend/views/*`, tests |
| `django-cors-headers==4.9.0` | `corsheaders` app and `CorsMiddleware` | `main/settings.py` |
| `waitress==3.0.2` | Embedded production WSGI server | `launcher.py` |
| `python-dotenv==1.1.1` | Loads `.env` (dev search and frozen beside-exe) | `main/settings.py`, `launcher.py` |
| `cryptography>=44.0.0` | Fernet encryption for stored AI API keys. Also generates the key on first run. | `backend/ai_crypto.py`, `launcher.py` |
| `pymupdf>=1.24.0` (module `fitz`) | Renders PDF pages to images for AI product import | `backend/views/api_product_import_views.py` |
| `langchain-openai>=0.3.0` | `ChatOpenAI` client for image extraction against an OpenAI-compatible endpoint | `backend/vlm_extract.py` |
| `langchain-core>=0.3.0` | Chat message types used with `ChatOpenAI` | `backend/vlm_extract.py` |
| `pydantic==2.11.7` | Imported directly by the extraction module | `backend/vlm_extract.py` |

### 8.2 Used indirectly (no direct import in project code)

| Package (pin) | Why it is present |
|---|---|
| `pillow==11.3.0` | Required by Django `ImageField`. `Company.logo` uses it. |
| `tzdata==2025.2` | Windows has no system timezone database. Bundled by the spec. |
| `asgiref`, `sqlparse` | Django dependencies |
| `openai` (not pinned), `httpx`, `httpcore`, `h11`, `anyio`, `sniffio`, `certifi`, `idna`, `urllib3`, `charset-normalizer`, `pydantic-core`, `annotated-types`, `typing-inspection`, `typing-extensions` | Transitive dependencies of the LangChain, OpenAI, httpx, and pydantic stack |
| `cffi`, `pycparser` | Backend for `cryptography` |
| `packaging`, `markupsafe`, `jinja2`, `pyyaml`, `six`, `python-dateutil`, `tenacity`, `cachetools`, `rsa`, `pyasn1`, `pyasn1-modules`, `colorama`, `narwhals`, `requests`, `chardet`, `click` | Common transitive pins. Exact parent not verified. |

### 8.3 No project import found

These are pinned but nothing in the project imports them. Some are probably transitive
dependencies of something else in the list. Others look like leftovers from tooling, such as
`cookiecutter` and `djhtml`. Verify before removing anything.

| Package (pin) | Notes |
|---|---|
| `plotly==6.2.0` | The dashboard loads plotly.js from `cdn.plot.ly` at runtime (`frontend/src/features/dashboard/components/usePlotlyCharts.ts`). The Python package is not imported. |
| `django-htmx==1.23.1`, `django-tailwind==4.0.1` | Not in `INSTALLED_APPS`. The frontend is React, not HTMX or Tailwind templates. |
| `djhtml==3.0.8` | Template indenter. Not used at runtime. |
| `cookiecutter==2.6.0` | Project templating. Not used at runtime. Its installed metadata requires `binaryornot`, `arrow`, `python-slugify`, and `rich`. |
| `arrow`, `binaryornot`, `python-slugify`, `text-unidecode`, `rich`, `markdown-it-py`, `mdurl`, `pygments` | Dependencies of `cookiecutter` and `rich`, per their installed metadata. No project import. |
| `types-python-dateutil==2.9.0.20250516` | Type stubs for `python-dateutil`. No runtime use. |
| `websockets==15.0.1`, `zopfli==0.2.3.post1`, `brotli==1.1.0` | No import found |
| `arabic-reshaper==3.0.0`, `python-bidi==0.6.6` | Listed in the spec's collection list. No import found. |
| `fonttools`, `tinycss2`, `tinyhtml5`, `cssselect2`, `pydyf`, `pyphen`, `webencodings` | WeasyPrint-family libraries. The spec names all of them except `webencodings`. `weasyprint` itself is not pinned or imported. |

### 8.4 Build-only

| Package | Notes |
|---|---|
| `pyinstaller` | Commented out in `req.txt`, so it is not pinned. The current `.venv` has `pyinstaller-6.22.0` installed. Install it separately before running `build_exe.ps1`. |

---

## 9. Notes and gotchas

Items are roughly ordered by risk within each group. Behavior marked "observed" was checked by
probing the dev settings with Django's test client.

### 9.1 Secrets

- **Committed secret key.** `SECRET_KEY` falls back to a `django-insecure-...` literal in
  `main/settings.py`. The packaged build uses the same literal unless `.env` sets `SECRET_KEY`.
  Set `SECRET_KEY` in `.env` for any real deployment.
- **AI key is irreplaceable.** `AI_ENCRYPTION_KEY` must never change after AI settings are saved.
  `ai_crypto.decrypt_secret` returns an empty string when decryption fails. A changed key shows
  saved keys as blank with no error. Back up `.env` with `db.sqlite3`.
- **Dev AI key depends on SECRET_KEY.** When `AI_ENCRYPTION_KEY` is unset in dev, the key is derived
  from `SECRET_KEY`. Setting or changing `SECRET_KEY` after saving AI settings silently orphans
  them.
- **`.env` is plaintext.** It holds the AI key and is not protected beyond normal file permissions.
- **Dev `.env` can come from above the project.** The upward search in section 4.1 has no limit
  short of the drive root, and it gives no warning when it loads a file outside the project.
- **Malformed AI key is not checked at startup.** Saving a new API key then raises an unhandled
  `ValueError` in `backend/views/api_ai_settings_views.py` (no try/except), so the request returns
  HTTP 500. Saved keys read back blank.

### 9.2 Debug and routing

- **DEBUG defaults to on in dev.** `DJANGO_DEBUG` defaults to `1`. The frozen build forces it off.
- **DEBUG off in dev with no allowed hosts rejects everything.** With `DJANGO_DEBUG=0` and an empty
  `DJANGO_ALLOWED_HOSTS`, Django returns 400 for every request.
- **Unknown API paths return HTML.** Observed: `GET /api/does-not-exist/` returns 200 with
  `text/html` (the SPA `index.html`), not a JSON 404. Clients that expect JSON errors for
  unknown routes will misparse. Missing `/assets/*` files also return `index.html` with 200. A
  stale hashed script URL therefore loads HTML and fails as a module error.
- **Media is unauthenticated.** `/media/<path>` is always mounted and does no login check. It is
  bound to loopback, so exposure is limited to the local machine. It still means any file in
  `media/` is reachable by URL.
- **No HSTS, secure cookies, or SSL redirect.** Django's defaults still send `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, and `Referrer-Policy: same-origin`. Checked with the test client.
  This is fine for loopback HTTP. Any network exposure would need changes.

### 9.3 Static files

- **`/static/` fails in dev under the plain WSGI path.** In DEBUG, `main/urls.py` adds
  `static(STATIC_URL)` with no `document_root`. Observed: `GET /static/admin/css/base.css` returns
  500 (`TypeError` in `django.views.static.serve`). `manage.py runserver` masks this, because the
  staticfiles handler serves `/static/` before URL routing. `python launcher.py` in dev does not,
  so the admin loses its CSS. The frozen build (DEBUG off) is unaffected.
- **Admin styling in launcher dev mode.** Same cause as above. Use `runserver` for admin work in dev.

### 9.4 Frontend build dependency

- **`/` returns 404 without a build.** In dev with the launcher, or with runserver on port 8000, the
  SPA is only served when `frontend/dist` exists. Otherwise `serve_frontend` raises "Frontend build
  not found."
- **Dashboard charts need the internet.** Plotly is loaded from `cdn.plot.ly` at runtime. Offline
  machines get no charts.

### 9.5 Port configuration

- **QUOTEX_PORT is honored unevenly.** The frozen launcher reads it from `.env` and binds to it.
  Dev `python launcher.py` reads only the process environment, because its `.env` load is
  frozen-only. Settings loads `.env` later in dev, so a value set only in `.env` changes the CORS
  origin but not the bind port.
- **runserver ignores QUOTEX_PORT.** `manage.py runserver` uses 8000 unless given an address.
- **The Vite proxy is hard-coded** to `http://127.0.0.1:8000` in `frontend/vite.config.ts`.

### 9.6 Migrations and dev workflow

- **Migrations run only on launcher start (and manage or transfer).** `runserver` and `run.ps1` do
  not migrate. After pulling schema changes, run `python manage.py migrate` or you will get
  "no such table" or "no such column" errors.
- **Frozen upgrades migrate automatically.** When only `QuoteX.exe` is replaced, any new migrations
  apply on its first launch, against the existing database.

### 9.7 Packaging

- **Stale comment in build_exe.ps1.** Step 3 says collectstatic gathers "frontend bundles". It does
  not. The React build is bundled separately from `frontend/dist` through the spec.
- **The spec's `weasyprint` entry matches nothing.** `weasyprint` is neither pinned in `req.txt` nor
  installed in `.venv`. `_safe_collect` swallows the miss, so the build stays silent about it.
- **Missing heavy packages do not fail the build.** `build_exe.ps1` checks only `waitress` and
  `PyInstaller` (step 1). The spec's `_safe_collect` returns nothing on any error, so a bundle can
  lack `langchain_openai` or `pymupdf` and still build. The AI import then fails at runtime, because
  the `langchain` and `fitz` imports are inside functions.
- **Staging folders are not ignored.** `.quotex-build-dist/` and `.quotex-build-work/` are not in
  `.gitignore`. They remain if a build fails part way.
- **Bundle size.** The current `dist/QuoteX/QuoteX.exe` is about 79 MB. `docs/packaging.md` says
  about 170 MB, which is stale.
- **One-file startup cost.** Each launch unpacks the runtime to `%TEMP%` before the browser
  opens. `docs/packaging.md` notes that antivirus products flag one-file exes more often.
- **QuoteX.log is never rotated.** It is opened in append mode with no size limit.

### 9.8 Documentation and repo hygiene

- **Root README deleted.** Commit `c584e50` removed `README.md`. The last version describes an
  older HTMX, Tailwind, and Google GenAI stack. It refers to `templates/` and `theme/` folders
  that no longer exist, and it lists `GOOGLE_API_KEY`, which the code does not read. Only
  `frontend/README.md` remains.
- **`docs/packaging.md` drifts from the code in three places:**
  1. Section 2 says `.env` is seeded with "AI encryption key + port". The launcher writes only
     `AI_ENCRYPTION_KEY`. `QUOTEX_PORT` is only read if the user adds it.
  2. Section 4 uses `import_legacy --old-media`. That flag does not exist. Logos are copied only
     through the transfer window.
  3. Section 7 says the bundle is about 170 MB. The measured build is about 79 MB.
- **Plan 4 says one-directory packaging.** `docs/plans/04-export-exe.md` chose PyInstaller
  one-directory mode. `QuoteX.spec` and `build_exe.ps1` build one-file mode.
- **Plans reference `AGENTS.md`.** The plans point to `AGENTS.md`. The repo has `AGENT.md`.
- **Settings header comment.** `main/settings.py` says it was generated with Django 5.1.7. The
  pinned version is 5.2.3.
- **Missing QuoteX_0.2 folder.** `AGENT.md` forbids touching `QuoteX_0.2/`. That folder is not in
  this working tree. The transfer tools look for it in several places, as section 5.3 lists.
- **Stray `nul` file.** The repo root contains a real file named `nul` whose content is a Windows
  "could not find files" message. It is probably the result of a `> nul` redirect run from a POSIX
  shell, which creates a file instead of using the Windows null device. It is gitignored by `/nul`
  and safe to delete. It was not removed here.
- **Subagent artifacts in git.** `.pi-subagents/` is committed. It holds run artifacts, not
  application code.
- **Uncommitted changes at snapshot.** `QuoteX.spec`, `build_exe.ps1`, `docs/packaging.md`,
  `launcher.py`, and `main/settings.py` are modified. `frontend/src/pages/LoginPage.tsx` is also
  modified. `docs/USER_MANUAL.md` and `docs/code/` are untracked. This document describes those
  working-tree versions.
