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

import json
import os
from pathlib import Path
from typing import Any

import sqlite3

from django.conf import settings
from django.db import connection, transaction

from backend.models import COMPANY_SNAPSHOT_FIELDS


class LegacyImportError(Exception):
    """Raised for unrecoverable transfer problems (missing DB, etc.)."""


# --------------------------------------------------------------------------- #
# Business tables wiped in the NEW db before import (reverse dependency order,
# so PROTECT/FOREIGN KEY constraints never block). auth_user and
# backend_useraisettings are intentionally KEPT (admin user + AI config).
# --------------------------------------------------------------------------- #
CLEAR_TABLES = [
    "backend_deliverynoteitem", "backend_deliverynote",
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
                  "tax_profile_id,company_profile_id,status,updated_at,"
                  "customer_name,customer_phone,tax_name,company_snapshot",
        "extra": "quote_snapshot",
    },
    {
        "table": "backend_quoteitem",
        "select": "id,unit_price,quantity,total_price,product_id,quote_id",
        "insert": "id,unit_price,quantity,total_price,product_id,quote_id,"
                  "cost_price,product_name,product_model_number,"
                  "product_manufacturer",
        "extra": "quoteitem_snapshot",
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


def _product_map(con: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    return {
        r["id"]: r
        for r in con.execute(
            "SELECT id, name, model_number, manfacturer, cost_price FROM backend_product"
        )
    }


def _customer_map(con: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    return {
        r["id"]: r
        for r in con.execute("SELECT id, name, phone FROM backend_coustomer")
    }


def _company_map(con: sqlite3.Connection) -> dict[int, dict[str, str]]:
    cols = ",".join(COMPANY_SNAPSHOT_FIELDS)
    return {
        r["id"]: {f: r[f] or "" for f in COMPANY_SNAPSHOT_FIELDS}
        for r in con.execute(f"SELECT id, {cols} FROM backend_company")
    }


def _tax_map(con: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    return {
        r["id"]: r
        for r in con.execute("SELECT id, name, rate, is_active FROM backend_tax")
    }


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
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

        product_map = _product_map(con)
        customer_map = _customer_map(con)
        company_map = _company_map(con)
        tax_map = _tax_map(con)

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
                    if spec["extra"] == "quote_snapshot":
                        cust = customer_map.get(r["customer_profile_id"])
                        customer_name = cust["name"] if cust else ""
                        customer_phone = (cust["phone"] or "") if cust else ""
                        co_id = r["company_profile_id"]
                        company_snapshot = (
                            json.dumps(company_map[co_id])
                            if co_id is not None and co_id in company_map
                            else None
                        )
                        tax_id = r["tax_profile_id"]
                        tax = tax_map.get(tax_id) if tax_id is not None else None
                        if tax is not None and tax["is_active"]:
                            effective_tax_rate = tax["rate"]
                            tax_name = tax["name"] or ""
                        else:
                            effective_tax_rate = r["tax_rate"]
                            tax_name = ""
                        tuples.append(
                            (
                                r["id"],
                                r["created_at"],
                                r["quote_date"],
                                r["customer_profile_id"],
                                effective_tax_rate,
                                r["tax_profile_id"],
                                r["company_profile_id"],
                                "active",
                                r["created_at"],
                                customer_name,
                                customer_phone,
                                tax_name,
                                company_snapshot,
                            )
                        )
                    elif spec["extra"] == "quoteitem_snapshot":
                        base = tuple(r[c] for c in sel_cols)
                        pid = r["product_id"]
                        prod = product_map.get(pid)
                        if prod is None:
                            skipped.append({
                                "id": r["id"], "reason": f"product {pid} missing "
                                "(cost_price set to 0)",
                            })
                            tuples.append(base + (0, "", "", ""))
                        else:
                            tuples.append(
                                base
                                + (
                                    prod["cost_price"],
                                    prod["name"] or "",
                                    prod["model_number"] or "",
                                    prod["manfacturer"] or "",
                                )
                            )
                    elif spec["extra"]:
                        base = tuple(r[c] for c in sel_cols)
                        tuples.append(
                            base + tuple(v for _, v in spec["extra"])
                        )
                    else:
                        tuples.append(tuple(r[c] for c in sel_cols))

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
