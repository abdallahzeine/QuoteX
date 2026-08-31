"""Tests for the legacy QuoteX 0.2 -> new schema transfer (Plan 4, Phase B).

Runs against Django's transactional test database (empty initially), so the
real dev database is never touched. The legacy folder is opened strictly
read-only and asserted byte-for-byte identical before/after. Only the
DATABASE is transferred — media is never copied.

The transfer is driven by the ``legacy_transfer_app`` Tkinter UI / the
``import_legacy`` management command; both call ``legacy_import`` in-process.
"""

import hashlib
import unittest
from pathlib import Path

from django.test import TestCase

from backend.services import legacy_import

# Locate the legacy QuoteX 0.2 DB wherever it lives (env override, project
# root, Desktop…). Tests skip when it is not present.
LEGACY_DB = legacy_import.legacy_default_db() or Path("QuoteX_0.2/QuoteX/db.sqlite3")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@unittest.skipUnless(LEGACY_DB.is_file(),
                     f"legacy DB not found (looked for {LEGACY_DB})")
class LegacyImportServiceTests(TestCase):
    def setUp(self):
        self.old_hash = _sha(LEGACY_DB)

    def test_preview_is_readonly_and_reports_counts(self):
        data = legacy_import.run_import(
            LEGACY_DB, dry_run=True, mode="refuse")
        self.assertTrue(data["dry_run"])
        self.assertEqual(data["old_counts"]["backend_company"], 4)
        self.assertEqual(data["old_counts"]["backend_product"], 347)
        self.assertTrue(data["integrity_ok"])
        # preview never writes -> each table read, written 0
        for row in data["imported"]:
            self.assertEqual(row["written"], 0)
            self.assertEqual(row["read"] > 0, True)
        # legacy untouched
        self.assertEqual(_sha(LEGACY_DB), self.old_hash)

    def test_refuse_mode_imports_into_empty_db(self):
        data = legacy_import.run_import(LEGACY_DB, mode="refuse")
        self.assertFalse(data["refused"])
        self.assertTrue(data["ok"])
        for r in data["reconciliation"]:
            self.assertTrue(r["ok"], r)
        self.assertEqual(_sha(LEGACY_DB), self.old_hash)

    def test_refuse_mode_refuses_when_data_exists(self):
        # First import populates the (empty) test DB.
        legacy_import.run_import(LEGACY_DB, mode="refuse")
        # Second run with safe 'refuse' mode must NOT wipe it.
        data = legacy_import.run_import(LEGACY_DB, mode="refuse")
        self.assertTrue(data["refused"])
        self.assertIn("already contains business data", data["error"])
        self.assertEqual(_sha(LEGACY_DB), self.old_hash)

    def test_replace_mode_rerun_is_idempotent(self):
        legacy_import.run_import(LEGACY_DB, mode="refuse")
        data = legacy_import.run_import(LEGACY_DB, mode="replace")
        self.assertFalse(data["refused"])
        self.assertTrue(data["ok"])
        for r in data["reconciliation"]:
            self.assertEqual(r["new"], r["old"])
        self.assertEqual(_sha(LEGACY_DB), self.old_hash)

    def test_unknown_mode_raises(self):
        with self.assertRaises(legacy_import.LegacyImportError):
            legacy_import.run_import(LEGACY_DB, mode="bogus")
