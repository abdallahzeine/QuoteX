"""
Legacy data transfer service — moves business data from the OLD QuoteX 0.2
database into the ACTIVE new schema.

==============================================================================
RULE (AGENT.md): QuoteX_0.2/ is READ-ONLY. It must NOT be modified.
The old DB is opened strictly with the sqlite3 URI ``?mode=ro`` and is NEVER
written to. All writes go to the configured (new) database only.
==============================================================================

This module is the single source of truth for the transfer. It is used by:

  * the ``import_legacy`` management command (CLI, tested during development),
  * the ``legacy-transfer`` Tkinter UI (the desktop interface shipped in the
    executable; see ``backend/services/legacy_transfer_app``).

It deliberately returns *structured* results (counts, integrity, per-table
read/written/skipped) so both the command's text output and the UI's report
share the exact same numbers. Only the DATABASE is transferred — media files
(e.g. company logos) are never copied.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import sqlite3

from django.conf import settings
from django.db import connection, transaction


class LegacyImportError(Exception):
    """Raised for unrecoverable transfer problems (missing DB, etc.)."""


class RefusedImport(Exception):
    """Raised when the new DB already has business data and mode == 'refuse'."""

    def __init__(self, result: dict):
        super().__init__(result.get("error") or "import refused")
        self.result = result


# --------------------------------------------------------------------------- #
# Business tables wiped in the NEW db before import (reverse dependency order,
# so PROTECT/FOREIGN KEY constraints never block). auth_user and
# backend_useraisettings are intentionally KEPT (admin user + AI config).
# --------------------------------------------------------------------------- #
CLEAR_TABLES = [
    "backend_invoiceitem", "backend_invoice",
    "backend_deliverynoteitem", "backend_deliverynote",
    "backend_salesorderitem", "backend_salesorder",
    "backend_quoteitem", "backend_quote",
    "backend_documentcounter",
    "backend_product", "backend_coustomer", "backend_company", "backend_tax",
]

SEQUENCE_RESET_TABLES = CLEAR_TABLES

# Tables whose old counts we report. backend_userpreferences has no new
# equivalent and is dropped by design.
COUNT_TABLES = [
    "backend_company", "backend_tax", "backend_product",
    "backend_coustomer", "backend_quote", "backend_quoteitem",
    "backend_userpreferences",
]

# Reconciliation tables (must exist in both old and new).
RECON_TABLES = [
    "backend_company", "backend_tax", "backend_product",
    "backend_coustomer", "backend_quote", "backend_quoteitem",
]

# Import specs: order respects FK dependencies.
#   select : OLD columns, ordered to match the NEW insert order
#   insert : NEW columns
#   extra  : None | "cost_price_snapshot" | [(col, value), ...]
TABLES = [
    {
        "table": "backend_company",
        "select": "id,name,email,phone,tax_code,commercial_registration,street,"
                  "building,area,post_code,add_no,country,city,short_address,"
                  "website,logo,is_active,created_at,updated_at,terms",
        "insert": "id,name,email,phone,tax_code,commercial_registration,street,"
                  "building,area,post_code,add_no,country,city,short_address,"
                  "website,logo,is_active,created_at,updated_at,terms",
        "extra": None,
    },
    {
        "table": "backend_tax",
        "select": "id,name,rate,description,is_active,created_at,updated_at",
        "insert": "id,name,rate,description,is_active,created_at,updated_at",
        "extra": None,
    },
    {
        "table": "backend_product",
        "select": "id,name,description,manfacturer,model_number,cost_price,"
                  "selling_price,product_type",
        "insert": "id,name,description,manfacturer,model_number,cost_price,"
                  "selling_price,product_type",
        "extra": None,
    },
    {
        "table": "backend_coustomer",
        "select": "id,name,phone",
        "insert": "id,name,phone",
        "extra": None,
    },
    {
        "table": "backend_quote",
        "select": "id,created_at,quote_date,customer_profile_id,tax_rate,"
                  "tax_profile_id,company_profile_id",
        "insert": "id,created_at,quote_date,customer_profile_id,tax_rate,"
                  "tax_profile_id,company_profile_id,status",
        "extra": [("status", "active")],  # new field, default active
    },
    {
        "table": "backend_quoteitem",
        "select": "id,unit_price,quantity,total_price,product_id,quote_id",
        "insert": "id,unit_price,quantity,total_price,product_id,quote_id,"
                  "cost_price",
        "extra": "cost_price_snapshot",  # derived from Product.cost_price
    },
]

# Referential-integrity checks run against the OLD db (read-only).
INTEGRITY_CHECKS = [
    ("quote.tax_profile dangling",
     "SELECT COUNT(*) FROM backend_quote q WHERE tax_profile_id IS NOT "
     "NULL AND tax_profile_id NOT IN (SELECT id FROM backend_tax)"),
    ("quote.company_profile dangling",
     "SELECT COUNT(*) FROM backend_quote q WHERE company_profile_id IS "
     "NOT NULL AND company_profile_id NOT IN (SELECT id FROM backend_company)"),
    ("quote.customer_profile dangling",
     "SELECT COUNT(*) FROM backend_quote q WHERE customer_profile_id "
     "NOT IN (SELECT id FROM backend_coustomer)"),
    ("quoteitem.product dangling",
     "SELECT COUNT(*) FROM backend_quoteitem qi WHERE product_id NOT "
     "IN (SELECT id FROM backend_product)"),
    ("quoteitem.quote dangling",
     "SELECT COUNT(*) FROM backend_quoteitem qi WHERE quote_id NOT IN "
     "(SELECT id FROM backend_quote)"),
]


# --------------------------------------------------------------------------- #
# Legacy-app discovery
# --------------------------------------------------------------------------- #
def legacy_default_db() -> Path | None:
    """Locate the OLD QuoteX 0.2 database (read-only source for transfers).

    Returns the first existing candidate, or ``None`` when not found.
    Search order:
      1. ``QUOTEX_LEGACY_DB`` env var (explicit override)
      2. ``<BASE_DIR>/QuoteX_0.2/QuoteX/db.sqlite3``  (next to this project)
      3. ``~/Desktop/QuoteX_0.2/QuoteX/db.sqlite3``   (common install spot)
      4. ``~/QuoteX_0.2/QuoteX/db.sqlite3``
    """
    candidates: list[Path] = []
    env = os.environ.get("QUOTEX_LEGACY_DB")
    if env:
        candidates.append(Path(env))
    candidates.append(settings.BASE_DIR / "QuoteX_0.2" / "QuoteX" / "db.sqlite3")
    home = Path.home()
    candidates.append(home / "Desktop" / "QuoteX_0.2" / "QuoteX" / "db.sqlite3")
    candidates.append(home / "QuoteX_0.2" / "QuoteX" / "db.sqlite3")
    for db in candidates:
        if db.is_file():
            return db
    return None


# --------------------------------------------------------------------------- #
# Low-level helpers
# --------------------------------------------------------------------------- #
def _open_old(path: str | Path) -> sqlite3.Connection:
    p = Path(path)
    if not p.is_file():
        raise LegacyImportError(f"OLD database not found: {path}")
    # STRICTLY read-only: this connection can never write to the old DB.
    uri = "file:" + str(p).replace("\\", "/").replace(" ", "%20") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def _q(con, sql: str) -> int:
    return con.execute(sql).fetchone()[0]


def _old_counts(con: sqlite3.Connection) -> dict[str, int | None]:
    counts: dict[str, int | None] = {}
    for t in COUNT_TABLES:
        try:
            counts[t] = _q(con, f"SELECT COUNT(*) FROM {t}")
        except sqlite3.Error:
            counts[t] = None  # table not present in old db
    return counts


def _integrity(con: sqlite3.Connection) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for label, sql in INTEGRITY_CHECKS:
        orphans = _q(con, sql)
        out.append({"label": label, "orphans": orphans, "ok": orphans == 0})
    return out


def _new_business_counts(cur) -> dict[str, int]:
    """Row counts in the NEW db's business tables (used to detect prior data)."""
    counts: dict[str, int] = {}
    for t in RECON_TABLES:
        try:
            counts[t] = cur.execute(
                f'SELECT COUNT(*) FROM "{t}"'
            ).fetchone()[0]
        except sqlite3.Error:
            counts[t] = 0
    return counts


def _has_business_data(cur) -> bool:
    """True if the new db already holds any business records."""
    return any(n > 0 for n in _new_business_counts(cur).values())


def _cost_map(con: sqlite3.Connection) -> dict[int, Any]:
    return {
        r["id"]: r["cost_price"]
        for r in con.execute("SELECT id, cost_price FROM backend_product")
    }


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def preview(old_db: str | Path) -> dict:
    """Read-only inspection: what the old DB holds + the current new DB state.

    Writes nothing. A thin delegate to ``run_import(dry_run=True)`` so the
    preview shown in the UI and the CLI always matches the real import's
    per-table read counts and refuse/replace plan.
    """
    return run_import(old_db, mode="refuse", dry_run=True)


def run_import(old_db: str | Path,
               mode: str = "refuse",
               dry_run: bool = False) -> dict:
    """Run the transfer (database only — no media is copied).

    mode:
      * ``"refuse"`` (default, safe): if the new db already has business data,
        nothing is written and the result is marked ``refused=True``.
      * ``"replace"``: clears the new business tables first (keeps auth_user +
        backend_useraisettings), then imports. Deterministic on re-run.

    dry_run: read everything, write nothing.

    Returns a structured result dict (see module docstring).
    """
    if mode not in ("refuse", "replace"):
        raise LegacyImportError(f"unknown mode: {mode!r}")

    old_path = Path(old_db)
    if not old_path.is_file():
        raise LegacyImportError(f"OLD database not found: {old_db}")

    con = _open_old(old_path)
    result: dict[str, Any] = {
        "old_db": str(old_path),
        "mode": mode,
        "dry_run": dry_run,
        "old_counts": {},
        "integrity": [],
        "integrity_ok": True,
        "new_has_business_data": False,
        "imported": [],
        "reconciliation": [],
        "dropped": ["backend_userpreferences"],
        "refused": False,
        "ok": False,
        "error": None,
    }

    try:
        result["old_counts"] = _old_counts(con)
        result["integrity"] = _integrity(con)
        result["integrity_ok"] = all(c["ok"] for c in result["integrity"])

        connection.ensure_connection()
        raw = connection.connection
        cur = raw.cursor()
        new_counts = _new_business_counts(cur)
        result["new_has_business_data"] = any(n > 0 for n in new_counts.values())

        # Refuse (safe default): never silently wipe existing user data.
        if mode == "refuse" and result["new_has_business_data"] and not dry_run:
            result["refused"] = True
            result["error"] = (
                "The new database already contains business data. Refusing to "
                "import to avoid overwriting it. Choose 'replace' to clear "
                "existing business data first and re-import from the legacy DB."
            )
            return result

        cost_map = _cost_map(con)

        if dry_run:
            result["actions"] = {
                "would_clear": mode == "replace" and result["new_has_business_data"],
                "would_refuse": mode == "refuse" and result["new_has_business_data"],
            }
            for spec in TABLES:
                table = spec["table"]
                n = con.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
                result["imported"].append({
                    "table": table, "read": n, "written": 0, "skipped": 0,
                })
            return result

        # Integrity guard: don't copy orphan FKs.
        if not result["integrity_ok"]:
            result["error"] = (
                "Integrity issues found in the old DB. Aborting to avoid "
                "copying orphan foreign keys."
            )
            return result

        do_clear = mode == "replace"

        with transaction.atomic():
            if do_clear:
                for t in CLEAR_TABLES:
                    cur.execute(f'DELETE FROM "{t}"')
                for t in CLEAR_TABLES:
                    cur.execute("DELETE FROM sqlite_sequence WHERE name = ?", (t,))

            for spec in TABLES:
                table = spec["table"]
                sel_cols = spec["select"].split(",")
                rows = con.execute(
                    f"SELECT {spec['select']} FROM {table}"
                ).fetchall()
                tuples = []
                skipped: list[dict[str, Any]] = []
                for r in rows:
                    base = tuple(r[c] for c in sel_cols)
                    if spec["extra"] == "cost_price_snapshot":
                        pid = r["product_id"]
                        cp = cost_map.get(pid, 0)
                        if pid not in cost_map:
                            skipped.append({
                                "id": r["id"], "reason": f"product {pid} missing "
                                "(cost_price set to 0)",
                            })
                        tuples.append(base + (cp,))
                    elif spec["extra"]:
                        tuples.append(
                            base + tuple(v for _, v in spec["extra"])
                        )
                    else:
                        tuples.append(base)

                ins_cols = spec["insert"].split(",")
                col_sql = ",".join(f'"{c}"' for c in ins_cols)
                placeholders = ",".join("?" for _ in ins_cols)
                sql = (f'INSERT INTO "{table}" ({col_sql}) '
                       f'VALUES ({placeholders})')
                cur.executemany(sql, tuples)
                result["imported"].append({
                    "table": table,
                    "read": len(rows),
                    "written": len(tuples),
                    "skipped": len(skipped),
                    "skipped_reasons": skipped,
                })

            # Reset sequences so the next AUTOINCREMENT continues from max(id)+1.
            for t in SEQUENCE_RESET_TABLES:
                cur.execute("DELETE FROM sqlite_sequence WHERE name = ?", (t,))
                cur.execute(
                    f'INSERT INTO sqlite_sequence(name, seq) '
                    f'VALUES (?, (SELECT COALESCE(MAX(id), 0) FROM "{t}"))',
                    (t,),
                )

        # Reconciliation (new db, same connection/txn already committed).
        for t in RECON_TABLES:
            new_n = _q(raw, f'SELECT COUNT(*) FROM "{t}"')
            old_n = result["old_counts"].get(t)
            result["reconciliation"].append({
                "table": t, "old": old_n, "new": new_n,
                "ok": new_n == old_n,
            })

        result["ok"] = all(r["ok"] for r in result["reconciliation"])
        return result
    finally:
        con.close()
