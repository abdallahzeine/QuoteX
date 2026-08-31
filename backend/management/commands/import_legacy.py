"""
import_legacy – transfer business data from the OLD QuoteX 0.2 database
(QuoteX_0.2/QuoteX/db.sqlite3) into the ACTIVE new database
(backend/models.py schema).

==============================================================================
RULE (AGENT.md): QuoteX_0.2/ is READ-ONLY. It must NOT be modified.
This command opens the old DB strictly with sqlite3 URI ?mode=ro and NEVER
writes to it. All writes go to the configured (new) database only.
==============================================================================

The transfer logic lives in ``backend.services.legacy_import`` and is shared
with the built-in ``legacy-transfer`` Tkinter UI
(``backend/services/legacy_transfer_app``), so the CLI and the desktop UI
always report the same numbers.

Usage:
    python manage.py import_legacy                    # safe: refuse if new DB has data
    python manage.py import_legacy --replace          # explicitly clear, then import
    python manage.py import_legacy --dry-run           # preview only, write nothing
    python manage.py import_legacy --old-db PATH       # point at a specific legacy db

Only the DATABASE is transferred — media files are never copied.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from backend.services import legacy_import

def _legacy_db_default() -> str:
    """Resolve the old app database (see legacy_import.legacy_default_db),
    falling back to the classic project-relative location."""
    db = legacy_import.legacy_default_db()
    base = settings.BASE_DIR
    return str(db) if db else str(base / "QuoteX_0.2" / "QuoteX" / "db.sqlite3")


OLD_DB_DEFAULT = _legacy_db_default()


class Command(BaseCommand):
    help = (
        "Import business data from the old QuoteX 0.2 DB into the active DB. "
        "Old DB is opened READ-ONLY (?mode=ro) and is never modified."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--old-db",
            default=str(OLD_DB_DEFAULT),
            help=f"Path to old sqlite DB (default: {OLD_DB_DEFAULT})",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Read old DB and report only; write nothing to the new DB.",
        )
        parser.add_argument(
            "--replace",
            action="store_true",
            help="Explicitly clear new business tables first, then import. "
                 "Keeps auth_user + AI settings.",
        )
        parser.add_argument(
            "--no-clear",
            action="store_true",
            help="Deprecated safe alias; imports without clearing and refuses "
                 "if business data already exists.",
        )

    def handle(self, *args, **options):
        old_db = options["old_db"]
        dry_run = options["dry_run"]
        if options["replace"] and options["no_clear"]:
            raise CommandError("--replace and --no-clear cannot be used together.")
        # Safe by default. Destructive replacement requires the explicit flag.
        mode = "replace" if options["replace"] else "refuse"

        self.stdout.write(self.style.MIGRATE_HEADING(
            f"Old DB (read-only): {old_db}"))
        self.stdout.write(self.style.WARNING(
            "QuoteX_0.2/ is READ-ONLY — old DB opened with ?mode=ro.\n"))

        try:
            data = legacy_import.run_import(
                old_db, mode=mode, dry_run=dry_run)
        except legacy_import.LegacyImportError as exc:
            self.stdout.write(self.style.ERROR(str(exc)))
            raise SystemExit(1)

        self._print(data)

    # ------------------------------------------------------------------ report

    def _print(self, d):
        self.stdout.write(self.style.MIGRATE_HEADING("Old counts:"))
        for t, n in d.get("old_counts", {}).items():
            self.stdout.write(f"  {t:30s} {n}")

        self.stdout.write(self.style.MIGRATE_HEADING("Integrity (old):"))
        for c in d.get("integrity", []):
            tag = self.style.SUCCESS("OK") if c["ok"] else \
                self.style.ERROR(f"{c['orphans']} orphan(s)")
            self.stdout.write(f"  {c['label']:32s} {tag}")

        self.stdout.write(self.style.MIGRATE_HEADING("New DB state:"))
        nc = d.get("new_counts", {})
        for t, n in nc.items():
            self.stdout.write(f"  {t:30s} {n}")
        self.stdout.write(
            "  already has business data: " +
            (self.style.ERROR("yes") if d.get("new_has_business_data")
             else self.style.SUCCESS("no")))

        if d.get("refused"):
            self.stdout.write(self.style.ERROR(
                "\nREFUSED — new DB already contains business data. "
                "Re-run with --replace to replace it (clears business data "
                "first, keeps auth_user + AI settings)."))
            return

        if d.get("dry_run"):
            self.stdout.write(self.style.WARNING("\nDRY RUN — nothing written."))
            m = d.get('mode')
            self.stdout.write(f"Would import (mode={m}, "
                              f"clear={m == 'replace' and d.get('new_has_business_data')}):")
            for row in d.get("imported", []):
                self.stdout.write(
                    f"  {row['table']:30s} read {row['read']}")
            return

        self.stdout.write(self.style.MIGRATE_HEADING("Imported:"))
        for row in d.get("imported", []):
            self.stdout.write(
                f"  {row['table']:30s} read={row['read']} "
                f"written={row['written']} skipped={row['skipped']}")
            for s in row.get("skipped_reasons", []):
                self.stdout.write(self.style.WARNING(
                    f"      id {s['id']}: {s['reason']}"))

        self.stdout.write(self.style.MIGRATE_HEADING(
            "Reconciliation (old -> new):"))
        all_ok = True
        for r in d.get("reconciliation", []):
            ok = r["ok"]
            all_ok = all_ok and ok
            tag = self.style.SUCCESS("OK") if ok else self.style.ERROR("MISMATCH")
            self.stdout.write(
                f"  {r['table']:30s} old={r['old']} new={r['new']}  {tag}")

        self.stdout.write(
            f"  {'backend_userpreferences':30s} dropped (no new equivalent)")

        if d.get("error"):
            self.stdout.write(self.style.ERROR("\n" + d["error"]))
            raise SystemExit(1)

        if all_ok:
            self.stdout.write(self.style.SUCCESS(
                "\nDone. All tables match."))
        else:
            self.stdout.write(self.style.ERROR(
                "\nDone but reconciliation mismatch — review."))
