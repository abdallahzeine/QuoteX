"""Tests for desktop packaging backend features:
- Data directory resolution (frozen default, env override, fallback, dev mode)
- Per-install secret generation (SECRET_KEY + AI_ENCRYPTION_KEY, never overwritten, never logged)
- Health endpoint with per-start token verification
- First-account setup endpoint (validators, CSRF, lockout after first user, concurrent race)
- Database backup before pending migrations, 5-backup retention, and restore on failure
"""

from __future__ import annotations

import logging
import os
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth.models import User
from django.db import close_old_connections
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from dotenv import dotenv_values
from rest_framework.test import APIClient

from main.db_upgrade import (
    DatabaseUpgradeError,
    backup_sqlite_database,
    migrate_with_backup,
    restore_sqlite_database,
)
from main.paths import ensure_secrets, resolve_data_dir


class DataDirResolutionTests(SimpleTestCase):
    def test_explicit_env_override_wins_in_frozen_and_dev_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            expected = Path(tmp).resolve()
            self.assertEqual(
                resolve_data_dir({"QUOTEX_DATA_DIR": tmp}, frozen=True), expected
            )
            self.assertEqual(
                resolve_data_dir({"QUOTEX_DATA_DIR": tmp}, frozen=False), expected
            )

    def test_frozen_defaults_to_localappdata_quotex_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            resolved = resolve_data_dir({"LOCALAPPDATA": tmp}, frozen=True)
            self.assertEqual(resolved, (Path(tmp) / "QuoteX" / "data").resolve())

    def test_frozen_falls_back_safely_when_localappdata_missing(self):
        resolved = resolve_data_dir({}, frozen=True)
        self.assertEqual(resolved.name, "data")
        self.assertEqual(resolved.parent.name, "QuoteX")

    def test_dev_mode_resolves_to_repo_root(self):
        resolved = resolve_data_dir({}, frozen=False)
        self.assertEqual(resolved, Path(settings.BASE_DIR).resolve())
        self.assertTrue((resolved / "manage.py").is_file())


class SecretGenerationTests(SimpleTestCase):
    def test_generates_both_secrets_once_and_never_overwrites_or_logs_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / "nested" / ".env"
            records: list[str] = []

            class _Capture(logging.Handler):
                def emit(self, record):
                    records.append(self.format(record))

            logger = logging.getLogger("quotex.test.secrets")
            logger.setLevel(logging.DEBUG)
            logger.propagate = False
            handler = _Capture()
            logger.addHandler(handler)
            try:
                env1: dict[str, str] = {}
                ensure_secrets(env_file, environ=env1, logger=logger)

                self.assertTrue(env_file.is_file())
                secret_1 = env1["SECRET_KEY"]
                ai_key_1 = env1["AI_ENCRYPTION_KEY"]
                self.assertGreaterEqual(len(secret_1), 40)
                # Valid Fernet key
                Fernet(ai_key_1.encode("ascii"))

                stored = dotenv_values(env_file)
                self.assertEqual(stored["SECRET_KEY"], secret_1)
                self.assertEqual(stored["AI_ENCRYPTION_KEY"], ai_key_1)

                # Secrets must NEVER appear in log output
                joined_logs = "\n".join(records)
                self.assertNotIn(secret_1, joined_logs)
                self.assertNotIn(ai_key_1, joined_logs)

                # Second call must keep both values intact even if environ has other values
                env2 = {"SECRET_KEY": "should-not-overwrite"}
                ensure_secrets(env_file, environ=env2, logger=logger)
                stored_after = dotenv_values(env_file)
                self.assertEqual(stored_after["SECRET_KEY"], secret_1)
                self.assertEqual(stored_after["AI_ENCRYPTION_KEY"], ai_key_1)
                self.assertEqual(env2["AI_ENCRYPTION_KEY"], ai_key_1)
            finally:
                logger.removeHandler(handler)

    def test_preserves_existing_ai_key_while_generating_missing_secret_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            existing_ai = Fernet.generate_key().decode("ascii")
            env_file.write_text(f"AI_ENCRYPTION_KEY='{existing_ai}'\n", encoding="utf-8")

            env: dict[str, str] = {}
            ensure_secrets(env_file, environ=env)
            stored = dotenv_values(env_file)
            self.assertEqual(stored["AI_ENCRYPTION_KEY"], existing_ai)
            self.assertEqual(env["AI_ENCRYPTION_KEY"], existing_ai)
            self.assertTrue(stored["SECRET_KEY"])
            self.assertGreaterEqual(len(stored["SECRET_KEY"]), 40)


class HealthEndpointTests(SimpleTestCase):
    def test_health_without_token_returns_ok(self):
        with override_settings(QUOTEX_HEALTH_TOKEN=""):
            resp = self.client.get(reverse("api_health"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok", "app": "quotex"})
        self.assertEqual(resp["Cache-Control"], "no-store")

    def test_health_with_token_requires_matching_header(self):
        with override_settings(QUOTEX_HEALTH_TOKEN="secret-start-nonce"):
            denied = self.client.get(reverse("api_health"))
            self.assertEqual(denied.status_code, 403)

            wrong = self.client.get(
                reverse("api_health"), HTTP_X_QUOTEX_TOKEN="wrong-nonce"
            )
            self.assertEqual(wrong.status_code, 403)

            ok = self.client.get(
                reverse("api_health"), HTTP_X_QUOTEX_TOKEN="secret-start-nonce"
            )
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(
                ok.json(),
                {"status": "ok", "app": "quotex", "token": "secret-start-nonce"},
            )

    def test_health_rejects_post(self):
        resp = self.client.post(reverse("api_health"))
        self.assertEqual(resp.status_code, 405)


class FirstAccountSetupTests(TestCase):
    def setUp(self):
        User.objects.all().delete()
        self.client = APIClient(enforce_csrf_checks=True)

    def _csrf(self) -> str:
        resp = self.client.get(reverse("api_setup"))
        self.assertEqual(resp.status_code, 200)
        return self.client.cookies["csrftoken"].value

    def test_setup_status_reports_true_when_no_users(self):
        resp = self.client.get(reverse("api_setup"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"needs_setup": True})
        self.assertTrue(resp.cookies["csrftoken"].value)

    def test_setup_requires_csrf(self):
        resp = self.client.post(
            reverse("api_setup"),
            {
                "username": "owner",
                "password": "StrongPassword!99",
                "password_confirm": "StrongPassword!99",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(User.objects.count(), 0)

    def test_setup_enforces_django_password_validators_and_confirmation(self):
        token = self._csrf()
        resp = self.client.post(
            reverse("api_setup"),
            {
                "username": "owner",
                "password": "123",
                "password_confirm": "456",
            },
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(resp.status_code, 400)
        body = resp.json()
        self.assertIn("password", body)
        self.assertIn("password_confirm", body)
        self.assertEqual(body["password_confirm"], ["Passwords do not match."])
        self.assertEqual(User.objects.count(), 0)

    def test_setup_creates_superuser_signs_in_and_locks_out_second_call(self):
        token = self._csrf()
        resp = self.client.post(
            reverse("api_setup"),
            {
                "username": "owner",
                "password": "StrongPassword!99",
                "password_confirm": "StrongPassword!99",
            },
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["username"], "owner")

        created = User.objects.get(username="owner")
        self.assertTrue(created.is_superuser)
        self.assertTrue(created.is_staff)

        # Already signed in
        me = self.client.get(reverse("api_me"))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["username"], "owner")

        # Setup status is now False
        status_resp = self.client.get(reverse("api_setup"))
        self.assertEqual(status_resp.json(), {"needs_setup": False})

        # Second attempt is rejected with 403
        token2 = self.client.cookies["csrftoken"].value
        second = self.client.post(
            reverse("api_setup"),
            {
                "username": "intruder",
                "password": "AnotherStrongPassword!88",
                "password_confirm": "AnotherStrongPassword!88",
            },
            format="json",
            HTTP_X_CSRFTOKEN=token2,
        )
        self.assertEqual(second.status_code, 403)
        self.assertEqual(User.objects.count(), 1)


class FirstAccountSetupRaceTests(TransactionTestCase):
    def test_concurrent_setup_requests_create_exactly_one_user(self):
        User.objects.all().delete()
        worker_count = 4
        barrier = threading.Barrier(worker_count)
        results: list[int] = []
        lock = threading.Lock()

        def worker(idx: int) -> None:
            close_old_connections()
            client = APIClient(enforce_csrf_checks=True)
            client.get(reverse("api_setup"))
            token = client.cookies["csrftoken"].value
            barrier.wait()
            resp = client.post(
                reverse("api_setup"),
                {
                    "username": f"racer_{idx}",
                    "password": f"UniqueStrongPass!{idx}99",
                    "password_confirm": f"UniqueStrongPass!{idx}99",
                },
                format="json",
                HTTP_X_CSRFTOKEN=token,
            )
            with lock:
                results.append(resp.status_code)
            close_old_connections()

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(results.count(201), 1, f"Expected one 201, got {results}")
        self.assertEqual(
            results.count(403), worker_count - 1, f"Expected rest 403, got {results}"
        )
        self.assertEqual(User.objects.count(), 1)


class DatabaseBackupAndRestoreTests(SimpleTestCase):
    def _create_sample_db(self, db_path: Path, value: str) -> None:
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS items (name TEXT)")
            conn.execute("DELETE FROM items")
            conn.execute("INSERT INTO items (name) VALUES (?)", (value,))
            conn.commit()
        finally:
            conn.close()

    def _read_sample_db(self, db_path: Path) -> list[str]:
        conn = sqlite3.connect(str(db_path))
        try:
            return [row[0] for row in conn.execute("SELECT name FROM items").fetchall()]
        finally:
            conn.close()

    def test_backup_uses_sqlite_api_and_keeps_newest_five(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            db_path = data_dir / "db.sqlite3"
            backups_dir = data_dir / "backups"
            self._create_sample_db(db_path, "v1")

            created: list[Path] = []
            base_time = time.time() - 100
            for i in range(7):
                self._create_sample_db(db_path, f"v{i}")
                b = backup_sqlite_database(db_path, backups_dir, max_backups=5)
                os.utime(b, (base_time + i, base_time + i))
                created.append(b)

            remaining = sorted(backups_dir.glob("db-*.sqlite3"))
            self.assertEqual(len(remaining), 5)
            # The newest backup has the latest data and is a valid SQLite DB
            self.assertEqual(self._read_sample_db(created[-1]), ["v6"])
            # The oldest two were pruned
            self.assertFalse(created[0].exists())
            self.assertFalse(created[1].exists())

    def test_skips_backup_when_no_pending_migrations(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            db_path = data_dir / "db.sqlite3"
            self._create_sample_db(db_path, "original")

            called = False

            def fake_migrate():
                nonlocal called
                called = True

            result = migrate_with_backup(
                data_dir,
                db_path=db_path,
                check_pending_fn=lambda: False,
                migrate_fn=fake_migrate,
            )
            self.assertIsNone(result)
            self.assertFalse(called)
            self.assertFalse((data_dir / "backups").exists())

    def test_backup_and_restore_on_runtime_error_like_migration_0041(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            db_path = data_dir / "db.sqlite3"
            self._create_sample_db(db_path, "before-upgrade")

            def failing_migrate():
                # Simulate a migration partially mutating the DB and leaving a WAL file,
                # then raising RuntimeError (like migration 0041 does for orphan notes).
                self._create_sample_db(db_path, "corrupted-halfway")
                Path(f"{db_path}-wal").write_bytes(b"stale-wal-bytes")
                raise RuntimeError(
                    "Upgrade stopped: delivery note(s) DN-001 have neither a quote "
                    "nor a sales order."
                )

            with patch("django.db.connections.close_all"):
                with self.assertRaises(DatabaseUpgradeError) as ctx:
                    migrate_with_backup(
                        data_dir,
                        db_path=db_path,
                        check_pending_fn=lambda: True,
                        migrate_fn=failing_migrate,
                    )

            err = ctx.exception
            self.assertTrue(err.restored)
            self.assertIsNotNone(err.backup_path)
            self.assertIn("DN-001", str(err))
            self.assertIn("restored", str(err).lower())
            # Database must be restored to its pre-upgrade contents and usable!
            self.assertEqual(self._read_sample_db(db_path), ["before-upgrade"])
            self.assertFalse(Path(f"{db_path}-wal").exists())

    def test_restore_sqlite_database_replaces_file_and_clears_sidecars(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "db.sqlite3"
            backup_path = root / "backup.sqlite3"
            self._create_sample_db(backup_path, "clean")
            self._create_sample_db(db_path, "broken")
            Path(f"{db_path}-journal").write_bytes(b"old-journal")

            restore_sqlite_database(backup_path, db_path)
            self.assertEqual(self._read_sample_db(db_path), ["clean"])
            self.assertFalse(Path(f"{db_path}-journal").exists())

    def test_restore_that_runs_out_of_disk_leaves_the_database_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "db.sqlite3"
            backup_path = root / "backup.sqlite3"
            journal = Path(f"{db_path}-journal")
            self._create_sample_db(backup_path, "clean")
            self._create_sample_db(db_path, "current")
            journal.write_bytes(b"journal")
            before = db_path.read_bytes()

            def half_copy(_source, target):
                Path(target).write_bytes(b"half")
                raise OSError("No space left on device")

            with patch("main.db_upgrade.shutil.copy2", side_effect=half_copy):
                with self.assertRaises(OSError):
                    restore_sqlite_database(backup_path, db_path)

            self.assertEqual(db_path.read_bytes(), before)
            self.assertTrue(journal.exists())
            self.assertEqual(list(root.glob(".restore-*")), [])
