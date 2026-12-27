"""
Legacy Data Transfer — desktop Tkinter UI (in-process replacement for the
removed React page + REST API).

The old in-app flow shipped a React page (``/settings/legacy-transfer/``) that
talked to ``/api/legacy/*``. That layer is gone. The transfer logic in
``backend.services.legacy_import`` is now driven directly, in-process, from
this Tkinter window — no HTTP involved:

    QuoteXBackend.exe legacy-transfer   (installed desktop app, via Start Menu)
    python launcher.py legacy-transfer  (dev)

The launcher bootstraps Django and runs migrations first, then calls
``main()`` here. ``main()`` also bootstraps Django itself when run directly
(e.g. ``python -m backend.services.legacy_transfer_app``) so the module stays
self-contained.

Only the DATABASE is transferred — media files are never copied.

RULE (AGENT.md): the OLD QuoteX 0.2 folder is READ-ONLY. ``legacy_import``
opens it with sqlite3 ``?mode=ro`` and never writes to it; only the active
(configured) database is written. This UI never copies or moves the old folder.
"""

from __future__ import annotations

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from django.conf import settings

from backend.services import legacy_import

DEFAULT_OLD_DB = "QuoteX_0.2/QuoteX/db.sqlite3"

_DB_FILETYPES = [
    ("SQLite databases", "*.sqlite3 *.db *.db3 *.sqlite"),
    ("All files", "*.*"),
]

# Human label for a backend table name (mirrors the old page's tableLabel()).
_TABLE_LABELS = {
    "coustomer": "Customers",
    "quoteitem": "Quote Items",
    "company": "Company",
    "tax": "Tax Profiles",
    "product": "Products",
    "quote": "Quotes",
    "userpreferences": "User Preferences",
}


def _table_label(table: str) -> str:
    name = table.replace("backend_", "")
    return _TABLE_LABELS.get(name, name.capitalize())


# --------------------------------------------------------------------------- #
# Report rendering
# --------------------------------------------------------------------------- #
def _format_report(d: dict) -> list[tuple[str, str]]:
    """Return [(text, tag), ...] lines for the report pane.

    tag is one of "", "heading", "ok", "warn", "error" (see build_ui).
    """
    lines: list[tuple[str, str]] = [("", "")]

    def add(text: str, tag: str = "") -> None:
        lines.append((text, tag))

    add("OLD COUNTS", "heading")
    for t, n in d.get("old_counts", {}).items():
        add(f"  {_table_label(t):<28} {n if n is not None else '—'}")
    add("", "")

    add("INTEGRITY (OLD DATABASE)", "heading")
    for c in d.get("integrity", []):
        tag = "ok" if c["ok"] else "error"
        label = "OK" if c["ok"] else f"{c['orphans']} orphan(s)"
        add(f"  {c['label']:<34} {label}", tag)
    add("", "")

    add("CURRENT APP DATABASE", "heading")
    if d.get("new_has_business_data"):
        add("  already contains business data — Safe mode will refuse. "
            "Use Replace to clear it first.", "warn")
    else:
        add("  empty — ready for a fresh import.", "ok")
    add("", "")

    if d.get("refused"):
        add("REFUSED", "error")
        add(f"  {d.get('error') or 'The new database already has business data.'}",
            "error")
        add("  Nothing was changed.", "error")
        return lines

    if d.get("dry_run"):
        add("DRY RUN — nothing written.", "warn")
        add(f"  mode={d.get('mode')} "
            f"clear={d.get('actions', {}).get('would_clear', False)}")
        for row in d.get("imported", []):
            add(f"  {_table_label(row['table']):<28} would read {row['read']}")
        return lines

    add("IMPORTED", "heading")
    for row in d.get("imported", []):
        skipped = row.get("skipped") or 0
        add(f"  {_table_label(row['table']):<28} read={row['read']} "
            f"written={row['written']} skipped={skipped}")
        for s in row.get("skipped_reasons", []):
            add(f"      id {s['id']}: {s['reason']}", "warn")
    add("", "")

    add("RECONCILIATION (OLD -> NEW)", "heading")
    all_ok = True
    for r in d.get("reconciliation", []):
        ok = r["ok"]
        all_ok = all_ok and ok
        tag = "ok" if ok else "error"
        add(f"  {_table_label(r['table']):<28} old={r['old']} new={r['new']}"
            f"   {'OK' if ok else 'MISMATCH'}", tag)
    add("  userpreferences          dropped (no new equivalent)")
    add("", "")

    if d.get("error"):
        add(d["error"], "error")
    elif all_ok:
        add("DONE — all tables match.", "ok")
    else:
        add("DONE but reconciliation mismatch — review.", "error")

    return lines


# --------------------------------------------------------------------------- #
# UI
# --------------------------------------------------------------------------- #
class LegacyTransferApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.preview_data: dict | None = None
        self.busy = False

        root.title("QuoteX — Legacy Data Transfer")
        root.geometry("860x640")
        root.minsize(720, 520)

        self._build_ui()
        self._defaults()

    # -- widgets ------------------------------------------------------------
    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}

        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill=tk.BOTH, expand=True)

        # --- Source panel ---
        src = ttk.LabelFrame(outer, text=" Source ", padding=10)
        src.pack(fill=tk.X, **pad)

        row1 = ttk.Frame(src)
        row1.pack(fill=tk.X, pady=2)
        ttk.Label(row1, text="Legacy database file:").pack(side=tk.LEFT)
        self.old_db_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.old_db_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        ttk.Button(row1, text="Browse…", command=self._browse_db).pack(side=tk.LEFT)
        ttk.Label(src, text="Usually …/QuoteX 0.2/QuoteX/db.sqlite3 — opened "
                            "read-only, never modified.",
                  foreground="#666").pack(anchor=tk.W, pady=(0, 4))

        ttk.Label(src, text="Only the database is transferred; media files "
                            "(e.g. company logos) are not copied.",
                  foreground="#666").pack(anchor=tk.W, pady=(0, 0))

        # --- Mode + actions ---
        act = ttk.LabelFrame(outer, text=" Run transfer ", padding=10)
        act.pack(fill=tk.X, **pad)

        self.mode_var = tk.StringVar(value="refuse")
        ttk.Radiobutton(act, text="Safe — refuse if the app already has data",
                        value="refuse", variable=self.mode_var).pack(anchor=tk.W)
        ttk.Radiobutton(act, text="Replace — clear business data first, then import "
                                  "(keeps your login and AI settings)",
                        value="replace", variable=self.mode_var).pack(anchor=tk.W)

        btns = ttk.Frame(act)
        btns.pack(fill=tk.X, pady=(8, 0))
        self.btn_preview = ttk.Button(btns, text="Preview", command=self._on_preview)
        self.btn_preview.pack(side=tk.LEFT)
        self.btn_import = ttk.Button(btns, text="Import", command=self._on_import)
        self.btn_import.pack(side=tk.LEFT, padx=6)
        self.status_var = tk.StringVar(value="")
        ttk.Label(btns, textvariable=self.status_var,
                  foreground="#555").pack(side=tk.LEFT, padx=10)

        # --- Report ---
        rep = ttk.LabelFrame(outer, text=" Report ", padding=6)
        rep.pack(fill=tk.BOTH, expand=True, **pad)

        self.text = tk.Text(rep, wrap=tk.NONE, height=18, relief=tk.SUNKEN,
                            borderwidth=1, font=("Consolas", 9))
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(rep, orient=tk.VERTICAL, command=self.text.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.text.configure(yscrollcommand=sb.set)

        self.text.tag_configure("heading", font=("Segoe UI", 9, "bold"))
        self.text.tag_configure("ok", foreground="#1a7f37")
        self.text.tag_configure("warn", foreground="#9a6700")
        self.text.tag_configure("error", foreground="#cf222e")

        self.text.insert(tk.END, "QuoteX — Legacy Data Transfer\n\n"
                                 "Point at your old QuoteX 0.2 database, click "
                                 "Preview to inspect it, then Import.\n"
                                 "Safe mode refuses to overwrite data; Replace "
                                 "clears business data first (admin login and AI "
                                 "settings are kept).\n"
                                 "The old folder is strictly read-only and is "
                                 "never modified.\n")

    def _defaults(self) -> None:
        """Pre-fill the source path from the legacy app on disk.

        ``legacy_import.legacy_default_db()`` searches the env override, the
        project root and the Desktop (common install spots) and returns the
        first old database it finds. Falls back to the classic project-relative
        default so browse still works out of the box.
        """
        db = legacy_import.legacy_default_db()
        base = Path(settings.BASE_DIR)
        self.old_db_var.set(str(db) if db else str(base / DEFAULT_OLD_DB))

    # -- helpers ------------------------------------------------------------
    def _browse_db(self) -> None:
        path = filedialog.askopenfilename(
            title="Select the legacy QuoteX 0.2 database",
            filetypes=_DB_FILETYPES,
            initialdir=os.path.dirname(self.old_db_var.get() or "."),
        )
        if path:
            self.old_db_var.set(path)

    def _paths(self) -> str | None:
        old_db = self.old_db_var.get().strip()
        if not old_db:
            messagebox.showwarning("Missing path",
                                   "Choose the legacy database file first.",
                                   parent=self.root)
            return None
        if not Path(old_db).is_file():
            messagebox.showerror("Database not found",
                                 f"Old database not found:\n{old_db}",
                                 parent=self.root)
            return None
        return old_db

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        self.btn_preview.configure(state=state)
        self.btn_import.configure(state=state)
        self.root.configure(cursor="watch" if busy else "")

    # -- worker plumbing ----------------------------------------------------
    def _run_worker(self, fn, on_done) -> None:
        """Run fn in a background thread, marshal its result back to the UI
        thread via root.after. fn returns (ok, payload)."""
        self._set_busy(True)

        def target():
            try:
                ok, payload = fn()
            except Exception as exc:  # noqa: BLE001 - surface any failure in UI
                ok, payload = False, str(exc)
            self.root.after(0, lambda: self._worker_done(ok, payload, on_done))

        threading.Thread(target=target, daemon=True).start()

    def _worker_done(self, ok: bool, payload, on_done) -> None:
        self._set_busy(False)
        on_done(ok, payload)

    # -- preview ------------------------------------------------------------
    def _on_preview(self) -> None:
        old_db = self._paths()
        if not old_db:
            return
        self.preview_data = None
        self.status_var.set("Previewing…")

        def work():
            data = legacy_import.run_import(
                old_db, mode="refuse", dry_run=True)
            return True, data

        def done(ok, payload):
            if not ok:
                self.status_var.set("")
                messagebox.showerror("Preview failed", payload, parent=self.root)
                return
            self.preview_data = payload
            self.status_var.set("Preview ready.")
            self._render(payload)

        self._run_worker(work, done)

    # -- import -------------------------------------------------------------
    def _on_import(self) -> None:
        old_db = self._paths()
        if not old_db:
            return
        mode = self.mode_var.get()

        # Decide whether Replace needs a confirmation (mirrors the old page:
        # only warn when the app already holds business data).
        if mode == "replace" and self.preview_data is not None \
                and self.preview_data.get("new_has_business_data"):
            if not self._confirm_replace():
                return
            self._start_import(old_db, mode)
            return

        if mode == "replace":
            # No fresh preview: check quickly (dry-run, read-only) first.
            self.status_var.set("Checking current data…")

            def work():
                data = legacy_import.run_import(
                    old_db, mode="refuse", dry_run=True)
                return True, data

            def done(ok, payload):
                if not ok:
                    self.status_var.set("")
                    messagebox.showerror("Check failed", payload, parent=self.root)
                    return
                self.preview_data = payload
                if payload.get("new_has_business_data"):
                    if not self._confirm_replace():
                        return
                self._start_import(old_db, mode)

            self._run_worker(work, done)
            return

        self._start_import(old_db, mode)

    def _confirm_replace(self) -> bool:
        return messagebox.askyesno(
            "Replace existing data?",
            "The app already contains business data.\n\n"
            "Replace mode will DELETE all current business data (companies, "
            "products, customers, quotes, delivery notes) and import the "
            "legacy data instead. Your admin login and AI settings are "
            "kept.\n\n"
            "This cannot be undone. Continue?",
            icon=messagebox.WARNING,
            parent=self.root,
        )

    def _start_import(self, old_db: str, mode: str) -> None:
        self.status_var.set("Importing… (old database is read-only)")

        def work():
            data = legacy_import.run_import(
                old_db, mode=mode, dry_run=False)
            return True, data

        def done(ok, payload):
            if not ok:
                self.status_var.set("")
                messagebox.showerror("Import failed", payload, parent=self.root)
                return
            self.status_var.set("Finished.")
            self._render(payload)
            if payload.get("refused"):
                messagebox.showwarning(
                    "Import refused",
                    payload.get("error") or "The new database already has data.",
                    parent=self.root)
            elif payload.get("ok"):
                messagebox.showinfo("Success",
                                    "Legacy data imported successfully.",
                                    parent=self.root)
            else:
                messagebox.showwarning(
                    "Import finished with issues",
                    "Review the report below for mismatches or warnings.",
                    parent=self.root)

        self._run_worker(work, done)

    # -- output -------------------------------------------------------------
    def _render(self, data: dict) -> None:
        self.text.configure(state=tk.NORMAL)
        self.text.delete("1.0", tk.END)
        for line, tag in _format_report(data):
            self.text.insert(tk.END, line + "\n", tag)
        self.text.configure(state=tk.DISABLED)


def main() -> int:
    """Bootstrap Django if needed, then run the Tkinter UI (blocking)."""
    if not settings.configured:
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "main.settings")
        import django
        django.setup()

    root = tk.Tk()
    try:
        if root.tk.call("tk", "windowingsystem") == "win32":
            ttk.Style(root).theme_use("vista")
    except tk.TclError:
        pass  # theme is cosmetic; ignore if unavailable
    app = LegacyTransferApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())