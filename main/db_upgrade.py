"""Safe database upgrades: consistent SQLite backup before migrate + restore on failure."""

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

MAX_BACKUPS = 5
_BACKUP_PREFIX = "db-"
_BACKUP_SUFFIX = ".sqlite3"


class DatabaseUpgradeError(RuntimeError):
    """Raised when applying pending database migrations fails."""

    def __init__(
        self,
        message: str,
        *,
        restored: bool = False,
        backup_path: Path | None = None,
        original: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.restored = restored
        self.backup_path = backup_path
        self.original = original


def backup_sqlite_database(
    db_path: Path,
    backups_dir: Path,
    *,
    max_backups: int = MAX_BACKUPS,
) -> Path:
    """Create a consistent SQLite backup using SQLite's online backup API.

    Keeps the newest ``max_backups`` backup files in ``backups_dir``.
    """
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    token = uuid.uuid4().hex[:6]
    backup_path = backups_dir / f"{_BACKUP_PREFIX}{stamp}-{token}{_BACKUP_SUFFIX}"

    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(backup_path))
    try:
        src.backup(dst)
        dst.commit()
    except Exception:
        dst.close()
        src.close()
        try:
            backup_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    else:
        dst.close()
        src.close()

    prune_backups(backups_dir, max_backups=max_backups)
    return backup_path


def prune_backups(backups_dir: Path, *, max_backups: int = MAX_BACKUPS) -> None:
    """Delete older backup files, keeping only the newest ``max_backups``."""
    if max_backups < 1 or not backups_dir.is_dir():
        return
    backups = sorted(
        (
            p
            for p in backups_dir.iterdir()
            if p.is_file()
            and p.name.startswith(_BACKUP_PREFIX)
            and p.name.endswith(_BACKUP_SUFFIX)
        ),
        key=lambda p: (p.stat().st_mtime_ns, p.name),
        reverse=True,
    )
    for stale in backups[max_backups:]:
        try:
            stale.unlink()
        except OSError:
            pass


def restore_sqlite_database(backup_path: Path, db_path: Path) -> None:
    """Restore ``db_path`` atomically from ``backup_path``."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.parent / f".restore-{uuid.uuid4().hex}.tmp"
    try:
        shutil.copy2(backup_path, tmp_path)
        # Once the copy is complete, remove WAL/SHM/journal sidecars so SQLite
        # does not replay failed frames over the restored database file.
        for suffix in ("-wal", "-shm", "-journal"):
            Path(f"{db_path}{suffix}").unlink(missing_ok=True)
        os.replace(tmp_path, db_path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def has_pending_migrations(connection) -> bool:
    """Return True if the Django database connection has unapplied migrations."""
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    targets = executor.loader.graph.leaf_nodes()
    return bool(executor.migration_plan(targets))


def migrate_with_backup(
    data_dir: Path,
    *,
    db_path: Path | None = None,
    logger: logging.Logger | None = None,
    max_backups: int = MAX_BACKUPS,
    migrate_fn: Callable[[], None] | None = None,
    check_pending_fn: Callable[[], bool] | None = None,
) -> Path | None:
    """Back up an existing SQLite database before running pending migrations.

    Returns the backup ``Path`` if a backup was taken, or ``None`` if no backup
    was needed (e.g. fresh install or no pending migrations). If migration
    fails, restores the backup (when one was taken) and raises
    ``DatabaseUpgradeError`` with a user-readable message.
    """
    from django.core.management import call_command
    from django.db import connection, connections

    resolved_db = (db_path or (data_dir / "db.sqlite3")).resolve()
    backups_dir = data_dir / "backups"

    # Check before opening Django's connection, because opening SQLite on a
    # fresh install creates an empty file on disk.
    db_existed = resolved_db.is_file() and resolved_db.stat().st_size > 0

    if check_pending_fn is not None:
        pending = check_pending_fn()
    else:
        pending = has_pending_migrations(connection)

    if not pending:
        return None

    backup_path: Path | None = None
    if db_existed:
        connections.close_all()
        backup_path = backup_sqlite_database(
            resolved_db, backups_dir, max_backups=max_backups
        )
        if logger is not None:
            logger.info("Backed up database before upgrade to %s", backup_path)

    run_migrate = migrate_fn or (
        lambda: call_command("migrate", interactive=False, verbosity=1)
    )

    try:
        run_migrate()
    except Exception as exc:
        if logger is not None:
            logger.exception("Database migration failed: %s", exc)
        restored = False
        restore_note = ""
        if backup_path is not None and backup_path.is_file():
            connections.close_all()
            try:
                restore_sqlite_database(backup_path, resolved_db)
                restored = True
                restore_note = (
                    "\n\nYour previous database was restored automatically and "
                    "remains safe to use."
                )
                if logger is not None:
                    logger.info(
                        "Restored database from %s after migration failure",
                        backup_path,
                    )
            except Exception as restore_exc:
                if logger is not None:
                    logger.exception(
                        "Failed to restore database from %s: %s",
                        backup_path,
                        restore_exc,
                    )
                restore_note = (
                    f"\n\nAutomatic restore failed ({restore_exc}). "
                    f"A backup is available at: {backup_path}"
                )

        detail = str(exc).strip() or exc.__class__.__name__
        raise DatabaseUpgradeError(
            f"{detail}{restore_note}",
            restored=restored,
            backup_path=backup_path,
            original=exc,
        ) from exc

    return backup_path
