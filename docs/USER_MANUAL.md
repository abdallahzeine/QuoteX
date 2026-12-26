# QuoteX.exe — Usage & Sharing Manual

QuoteX is one file, `QuoteX.exe`. Double-click it and the app opens in your browser. Everything runs on your own PC; nothing is sent to a server.

---

## 1. What you need

- Windows 10 or 11 (64-bit).
- A web browser (Edge, Chrome, Firefox).
- Nothing else: no Python, no Node, no installer.

Put `QuoteX.exe` in **its own folder** (for example `C:\QuoteX\` or `Documents\QuoteX\`). On first launch it creates its data files next to itself:

```text
QuoteX\
├── QuoteX.exe     the app (the only file you ship or update)
├── db.sqlite3     your database: customers, products, quotes, ...
├── media\         uploaded files (company logos, etc.)
├── .env           settings + AI encryption key (hidden-looking file, keep it)
└── QuoteX.log     log file, useful when something goes wrong
```

Do not put it on the Desktop loose or in `Downloads` — the data files will scatter there.

---

## 2. First run

1. Double-click `QuoteX.exe`. Wait about 5 seconds. No window appears; the browser opens at `http://127.0.0.1:8000/`.
2. Create your login. Open a terminal in the QuoteX folder (in Explorer: click the address bar, type `cmd`, press Enter) and run:

   ```text
   QuoteX.exe manage createsuperuser
   ```

   A console window opens. Enter a username, email (optional) and password. Press Enter to close it when done.
3. Back in the browser, sign in. Leave **Remember me** ticked so you stay signed in for 14 days.

---

## 3. Daily use

| You want to | Do this |
| --- | --- |
| Open QuoteX | Double-click `QuoteX.exe` (or a shortcut to it). |
| Close the browser tab | Fine. The app keeps running in the background. |
| Get back in | Double-click `QuoteX.exe` again. It reopens the browser on the same session — no new login. |
| Stop QuoteX completely | Task Manager (Ctrl+Shift+Esc) → find **QuoteX.exe** → End task. |
| Desktop shortcut | Right-click `QuoteX.exe` → Show more options → Send to → Desktop (create shortcut). |

Notes:

- Clicking the exe twice never starts two copies; the second click just opens the browser.
- If you sign in **without** Remember me, the session ends when the browser closes, and you sign in again.
- Ending QuoteX in Task Manager is safe; data is saved as you work.

---

## 4. Your data and backups

All your data is in the QuoteX folder. To back up, close QuoteX (Task Manager → End task) and copy these to a USB drive or cloud folder:

- `db.sqlite3`
- `media\`
- `.env`

To restore, put them back next to `QuoteX.exe`.

> **Important:** `.env` holds `AI_ENCRYPTION_KEY`. It encrypts saved AI API keys. If you lose or change it, saved AI keys cannot be read and must be entered again. Always back up `.env` together with `db.sqlite3`.

---

## 5. Moving data from old QuoteX 0.2

Do this once, right after the first run, before entering new data.

**Option A — window (easiest):**

```text
QuoteX.exe legacy-transfer
```

1. Pick the old database: `QuoteX_0.2\QuoteX\db.sqlite3`.
2. Optionally pick the old `QuoteX_0.2\QuoteX\media` folder so company logos come across.
3. Click **Preview** to see counts, then **Import**.

**Option B — command line:**

```text
QuoteX.exe manage import_legacy --dry-run                   preview only, nothing written
QuoteX.exe manage import_legacy                             import (refuses if new DB already has data)
QuoteX.exe manage import_legacy --replace                   wipe business data, import again
QuoteX.exe manage import_legacy --old-db "D:\old\db.sqlite3"   use a different old DB path
```

Without `--old-db` it looks, in order, at: the `QUOTEX_LEGACY_DB` environment variable, `QuoteX_0.2\QuoteX\db.sqlite3` next to `QuoteX.exe`, `Desktop\QuoteX_0.2\QuoteX\db.sqlite3`, then `<your user folder>\QuoteX_0.2\QuoteX\db.sqlite3`. The command line does not copy logos; use Option A for that.

The old database is opened read-only and is never changed. `--replace` keeps your login users and AI settings.

---

## 6. Updating to a new version

1. Stop QuoteX (Task Manager → End task).
2. Replace **only** `QuoteX.exe` with the new one.
3. Start it. Database changes apply automatically.

Never replace or delete `db.sqlite3`, `media\` or `.env` when updating.

---

## 7. Troubleshooting

| Problem | Fix |
| --- | --- |
| "Windows protected your PC" (SmartScreen) | Click **More info** → **Run anyway**. Happens because the exe is not code-signed. |
| Antivirus quarantines or blocks it | Restore it and add the QuoteX folder as an exception. One-file apps are sometimes flagged falsely. |
| Nothing happens on double-click | Wait 5–10 seconds (it unpacks first). Then check `QuoteX.log`. |
| Port 8000 already in use | Open `.env` in Notepad, add `QUOTEX_PORT=8010` (any free port), save, start again. |
| Browser shows the login page every time | Sign in with **Remember me** ticked. |
| Blank page / error | Stop QuoteX, start again. If it stays, send `QuoteX.log` to support. |
| Forgot password | `QuoteX.exe manage changepassword <username>` |

---

## 8. How to share QuoteX

### Build the file (developer machine)

From the project root in PowerShell:

```powershell
.\build_exe.ps1
```

Output: `dist\QuoteX\QuoteX.exe` (about 80 MB). That single file is what you share.

### Send it

- **Send only `QuoteX.exe`.** Zip it first (right-click → Compress to ZIP) — email and chat apps often block raw `.exe` files.
- Good channels: Google Drive / OneDrive / Dropbox link, WeTransfer, or a USB stick. Most email providers reject 80 MB attachments and `.exe` files.
- Send this manual with it (`docs/USER_MANUAL.md`, or export it to PDF).

> **Never send your own `db.sqlite3`, `media\` or `.env`.** They contain your customers, prices and your encryption key. The recipient's copy creates fresh ones on first run.

### What the recipient does

1. Unzip and put `QuoteX.exe` in its own folder (e.g. `C:\QuoteX\`).
2. Double-click; if SmartScreen appears: More info → Run anyway.
3. Create a login with `QuoteX.exe manage createsuperuser` (section 2).

### Fewer warnings (optional)

SmartScreen and antivirus warnings go away with a code-signing certificate (bought from a certificate authority, signed with `signtool`). Not required; the warning is a one-time click.
