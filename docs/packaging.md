# Packaging QuoteX as a Windows Desktop App

QuoteX ships as a native Windows desktop application: a Tauri 2 (Rust) window
embedding Microsoft WebView2, paired with the PyInstaller-packaged Django
backend, delivered as **one per-user NSIS installer**
(`dist\installer\QuoteX-Setup-<version>.exe`).

> **Critical rule:** Once any AI settings have been saved, **never change or
> lose `AI_ENCRYPTION_KEY`** in your data `.env` file. Always back up `.env`
> together with `db.sqlite3` and `media/`.

---

## 1. Prerequisites & Building

From the project root on Windows 11, with [`uv`](https://docs.astral.sh/uv/),
Node.js, and Rust (`stable-x86_64-pc-windows-msvc` + Visual Studio Build Tools)
installed:

```powershell
.\build_desktop.ps1          # incremental build (rebuilds only what changed)
.\build_desktop.ps1 -Clean   # full clean rebuild (clears caches, stamps, Rust release)
```

`desktop\rust-toolchain.toml` pins the Rust shell to
`stable-x86_64-pc-windows-msvc` without changing your global `rustup` default.
The single version number lives in `desktop\Cargo.toml` (`[package].version`)
and is used automatically by the Rust shell, the NSIS installer metadata, and
the output file name `dist\installer\QuoteX-Setup-<version>.exe`.

### Incremental build behavior

`build_desktop.ps1` keeps its build cache inside the git-ignored
`.quotex-build\` folder and hashes real inputs before running each stage:

1. **Isolated Python 3.12 build venv (`.quotex-build\venv`):** created and
   synced via `uv` from `req.txt` plus pinned `pyinstaller==6.22.0` whenever
   `req.txt` or the PyInstaller pin changes. Your dev `.venv` is never touched.
2. **Frontend (`frontend\` → `npm run build`):** runs only when frontend inputs
   change. If *only* the frontend changed, `build_desktop.ps1` skips
   `collectstatic`, PyInstaller, and Cargo — it swaps `_internal\frontend_dist\`
   and re-runs `tauri bundle` to repack the NSIS installer.
3. **Django `collectstatic` + PyInstaller (`QuoteX.spec`):** runs only when
   Python inputs or dependencies change, staging `QuoteXBackend.exe` and
   `_internal\` into `.quotex-build\backend\`. If Rust inputs did not change,
   Cargo is skipped and only `tauri bundle` runs.
4. **Tauri 2 Rust shell (`desktop\`):** compiled only when Rust/Tauri inputs
   change.
5. **NSIS installer publish:** atomically writes
   `dist\installer\QuoteX-Setup-<version>.exe`.

When nothing changed since the last successful build, `build_desktop.ps1`
detects the matching hashes and exits immediately.

---

## 2. Installing

Run `QuoteX-Setup-<version>.exe`:

- **Per-user install (no admin rights required):** installs into
  `%LOCALAPPDATA%\Programs\QuoteX\`.
- **Shortcuts:** adds Start Menu entries under **QuoteX**:
  - **QuoteX** (the desktop app)
  - **QuoteX Legacy Transfer** (imports data from QuoteX 0.2)
  - Optional Desktop shortcut on the finish screen.
- **WebView2:** uses the lightweight WebView2 Evergreen bootstrapper, which is a
  no-op on Windows 11 (where WebView2 is already present) and downloads the
  runtime only if missing.

### Windows SmartScreen warning

The installer is not code-signed. On a new PC, Windows Defender SmartScreen may
display *"Windows protected your PC"*. Click **More info** → **Run anyway** to
proceed with installation.

---

## 3. Where program files and user data live

Program files and user data are strictly separated:

| What | Location | Touched by install/update/uninstall? |
|---|---|---|
| Program files (`QuoteX.exe`, `backend\QuoteXBackend.exe`, `backend\_internal\`, `uninstall.exe`) | `%LOCALAPPDATA%\Programs\QuoteX\` | Yes (replaced on update, removed on uninstall) |
| User data (`db.sqlite3`, `media\`, `.env`, `logs\`, `backups\`, `webview\`, `window-state.json`) | `%LOCALAPPDATA%\QuoteX\data\` | **Never** |

You can override the data folder for advanced setups or testing with either
`QUOTEX_DATA_DIR=<path>` or `QuoteX.exe --data-dir <path>`.

Dev mode (`.\run.ps1`) is completely unchanged and continues using the project
root.

---

## 4. First run (new PC)

1. Launch **QuoteX** from the Start Menu (or desktop shortcut).
2. The window opens immediately with a loading screen while the hidden Python
   backend initializes the data folder, generates per-installation secrets into
   `%LOCALAPPDATA%\QuoteX\data\.env`, and runs migrations.
3. Because no user account exists yet, QuoteX displays **Create your account**:
   enter a username and password twice (validated by Django's password rules),
   and QuoteX creates your administrator account and signs you in automatically.
   Once an account exists, that setup endpoint is permanently disabled.

---

## 5. Bringing an existing database over

### From an existing QuoteX 1.x / previous desktop installation

1. Close QuoteX if it is running.
2. Open `%LOCALAPPDATA%\QuoteX\data\` (create it if you have not launched
   QuoteX yet).
3. Copy these three items into `%LOCALAPPDATA%\QuoteX\data\`:
   - `db.sqlite3`
   - `media\` (company logos and uploads)
   - `.env` — or specifically copy the `AI_ENCRYPTION_KEY=...` line from your
     old `.env` into `%LOCALAPPDATA%\QuoteX\data\.env` so saved AI API keys
     remain readable.
4. Launch **QuoteX**. If the copied database is from an older schema version,
   QuoteX automatically creates a consistent SQLite backup in
   `%LOCALAPPDATA%\QuoteX\data\backups\` before applying migrations.

### From legacy QuoteX 0.2

1. Launch **QuoteX** once (or start **QuoteX Legacy Transfer** directly from
   the Start Menu).
2. In **QuoteX Legacy Transfer**, browse to the old
   `QuoteX 0.2\QuoteX\db.sqlite3` (opened strictly read-only — never modified).
3. Click **Preview**, then **Import**.
   - **Safe** mode refuses to overwrite existing business data.
   - **Replace** mode clears business tables first while keeping your login and
     AI settings.
   - Only the database is transferred; media files (such as logos) are not
     copied.

---

## 6. Secrets, Backups, and Recovery

### Secrets (`.env`)

On first run, QuoteX generates two cryptographically random secrets into
`%LOCALAPPDATA%\QuoteX\data\.env`:

- `SECRET_KEY` (Django session/signing key)
- `AI_ENCRYPTION_KEY` (Fernet key encrypting saved AI API keys at rest)

Existing values are **never** overwritten and never written to logs.

### Automatic pre-upgrade backups

Whenever pending database migrations are detected against an existing
`db.sqlite3`:

1. QuoteX creates a consistent snapshot using SQLite's online backup API in
   `%LOCALAPPDATA%\QuoteX\data\backups\db-<timestamp>.sqlite3`.
2. The newest **5** backups are kept; older automatic backups are pruned.
3. Only after the backup succeeds do migrations run.
4. If a migration fails (for example, a data-integrity stop), QuoteX
   automatically restores the backup so your database stays usable, and displays
   the readable error message in the desktop window with **Try again** and
   **Open log folder** buttons.

### Manual backup & restore

- **Backup:** Close QuoteX, then copy `%LOCALAPPDATA%\QuoteX\data\db.sqlite3`,
  `%LOCALAPPDATA%\QuoteX\data\media\`, and `%LOCALAPPDATA%\QuoteX\data\.env`
  to safe storage.
- **Restore:** Close QuoteX, copy those three items back into
  `%LOCALAPPDATA%\QuoteX\data\` (removing any `-wal` / `-shm` / `-journal`
  files beside `db.sqlite3`), and start QuoteX again.

---

## 7. Updating & Uninstalling

### Updating

Run the new `QuoteX-Setup-<version>.exe`:

- If QuoteX is currently running, the installer prompts to close it cleanly
  (or closes it in silent mode) before replacing files.
- The installer removes the old `backend\` folder before extracting the new
  version so no stale runtime or frontend files remain.
- Your data folder (`%LOCALAPPDATA%\QuoteX\data\`) is never touched; schema
  migrations run automatically on the next launch (with an automatic backup
  first).

### Uninstalling

Uninstall **QuoteX** via Windows **Settings → Apps → Installed apps** (or
`%LOCALAPPDATA%\Programs\QuoteX\uninstall.exe`):

- Removes all program files, Start Menu entries, desktop shortcut, and
  installer registry keys.
- **Does not delete** `%LOCALAPPDATA%\QuoteX\data\`. To permanently remove your
  business data after uninstalling, delete `%LOCALAPPDATA%\QuoteX\data\`
  manually.

---

## 8. Management Commands & Troubleshooting

### Running Django management commands

`QuoteXBackend.exe` remains a console binary so administrators can run Django
management commands from PowerShell or Command Prompt with full terminal output:

```powershell
& "$env:LOCALAPPDATA\Programs\QuoteX\backend\QuoteXBackend.exe" manage createsuperuser
& "$env:LOCALAPPDATA\Programs\QuoteX\backend\QuoteXBackend.exe" manage check
```

To target a non-default data directory:

```powershell
& "$env:LOCALAPPDATA\Programs\QuoteX\backend\QuoteXBackend.exe" --data-dir C:\path\to\data manage createsuperuser
```

### Troubleshooting

- **Logs:** `%LOCALAPPDATA%\QuoteX\data\logs\` contains `shell.log` (Rust
  shell startup, port selection, health checks) and `backend.log` (Django
  migrations and Waitress server logs). If QuoteX fails to start or the backend
  stops unexpectedly, click **Open log folder** directly from the error screen.
- **Port selection:** QuoteX binds strictly to `127.0.0.1` and prefers port
  `18473` (or `QUOTEX_PORT` from `%LOCALAPPDATA%\QuoteX\data\.env`) so browser
  storage persists across launches. If that port is busy, the shell
  automatically picks a free local port and verifies the backend using a
  per-start health token on `/api/health/`.
- **Second launch:** Launching QuoteX while it is already running focuses the
  existing window instead of starting a second instance.
- **Process cleanup:** The Python backend runs inside a Windows Job Object with
  kill-on-close semantics, so closing or terminating `QuoteX.exe` always stops
  Python and any child processes with zero orphans.
- **PDF downloads:** Saved directly into your Windows **Downloads** folder with
  the document's filename (including Arabic characters) and a confirmation
  toast.
