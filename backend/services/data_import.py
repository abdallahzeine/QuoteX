"""Loads an old QuoteX database, replacing the live business data.

The upload is copied to a temporary folder and only that copy is opened. A file
from a later version is first brought to the current tables by the normal
migrations, run in a separate process that sees only the temporary folder.
Accounts, sessions and AI settings are never touched.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from django import forms
from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation, ValidationError
from django.db import Error as DjangoDatabaseError
from django.db import connection, transaction
from django.db.migrations.loader import MigrationLoader
from django.utils.dateparse import parse_datetime
from django.utils.text import get_valid_filename

from main.db_upgrade import backup_sqlite_database
from main.paths import is_frozen

from ..models import (
    Company,
    Coustomer,
    DeliveryNote,
    DeliveryNoteItem,
    DocumentCounter,
    PrintPreset,
    Product,
    Quote,
    QuoteItem,
    Tax,
)
from ..print_presets.schema import DOCUMENT_TYPES
from . import legacy_import

logger = logging.getLogger(__name__)

SQLITE_HEADER = b"SQLite format 3\x00"
MIGRATE_TIMEOUT_SECONDS = 300

# The tables that are copied, in insert order. They are deleted in reverse.
MODELS = (
    Company,
    Tax,
    Product,
    Coustomer,
    Quote,
    QuoteItem,
    DeliveryNote,
    DeliveryNoteItem,
    DocumentCounter,
    PrintPreset,
)
# What the user is told about, in both the old file and the live data.
COUNTED = {
    "quotes": Quote,
    "delivery_notes": DeliveryNote,
    "products": Product,
    "customers": Coustomer,
    "companies": Company,
    "taxes": Tax,
}
# Every QuoteX database has these.
CORE_MODELS = (Company, Tax, Product, Coustomer, Quote, QuoteItem)

NOT_QUOTEX = "This database is not from QuoteX. Choose the file named db.sqlite3 of your old QuoteX."
DAMAGED = "This database file is damaged and cannot be read."
NOT_UPDATED = (
    "QuoteX could not update this old file to the current format. "
    "Details are in the log file."
)
NEWER = "This file is from a newer version of QuoteX. Update QuoteX first, then load it."

_load_lock = threading.Lock()


class DataImportError(Exception):
    """A plain-English reason why nothing was loaded."""


class DataProblem(DataImportError):
    """The file is a QuoteX database, but its data cannot be loaded."""

    def __init__(self, *problems: str) -> None:
        super().__init__(" ".join(problems))
        self.problems = list(problems)


class ReplaceNeeded(DataImportError):
    """There is live data, and replacing it was not confirmed."""

    def __init__(self, live: dict[str, int]) -> None:
        super().__init__(
            "QuoteX already has data. Confirm that you want to replace it."
        )
        self.live = live


class LoadRunning(DataImportError):
    def __init__(self) -> None:
        super().__init__("Data is already being loaded. Wait until it has finished.")


@dataclass
class OldDatabase:
    path: Path
    kind: str  # "0.2" or "later"
    counts: dict[str, int]
    quote_dates: dict[str, str | None]
    logos: list[str]  # stored logo paths
    sequences: dict[str, int]  # last id the old app handed out, per table


def _table(model) -> str:
    return model._meta.db_table


def _columns(model) -> list[str]:
    return [field.column for field in model._meta.concrete_fields]


# --------------------------------------------------------------------------- #
# Reading the upload
# --------------------------------------------------------------------------- #
@contextmanager
def _uploaded_copy(upload) -> Iterator[Path]:
    with TemporaryDirectory(prefix="quotex-load-", ignore_cleanup_errors=True) as folder:
        path = Path(folder, "db.sqlite3")
        with path.open("wb") as copy:
            for chunk in upload.chunks():
                copy.write(chunk)
        yield path


def _read_only(path: Path):
    return closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True))


def _table_names(con: sqlite3.Connection) -> set[str]:
    return {
        name for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }


def _column_names(con: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in con.execute(f'PRAGMA table_info("{table}")')}


def _iso_utc(value) -> str | None:
    """A stored (UTC) date and time as ISO text."""
    try:
        parsed = parse_datetime(str(value))
    except ValueError:
        return None
    if parsed is None:
        return None
    return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).isoformat()


def _inspect(path: Path) -> OldDatabase:
    """Check that the copy is a sound QuoteX database and summarise it."""
    with path.open("rb") as file:
        if file.read(len(SQLITE_HEADER)) != SQLITE_HEADER:
            raise DataImportError(
                "This is not a database file. Choose the file named db.sqlite3."
            )
    try:
        with _read_only(path) as con:
            if [row[0] for row in con.execute("PRAGMA quick_check")] != ["ok"]:
                raise DataImportError(DAMAGED)
            tables = _table_names(con)
            if not {_table(model) for model in CORE_MODELS} <= tables:
                raise DataImportError(NOT_QUOTEX)
            quote_columns = _column_names(con, _table(Quote))
            kind = "later" if "status" in quote_columns else "0.2"
            if kind == "0.2" and any(
                not set(columns) <= _column_names(con, table)
                for table, columns in legacy_import.OLD_COLUMNS.items()
            ):
                raise DataImportError(NOT_QUOTEX)

            counts = {
                key: con.execute(f'SELECT COUNT(*) FROM "{_table(model)}"').fetchone()[0]
                if _table(model) in tables
                else 0
                for key, model in COUNTED.items()
            }
            first = last = None
            if "quote_date" in quote_columns:
                first, last = con.execute(
                    f'SELECT MIN(quote_date), MAX(quote_date) FROM "{_table(Quote)}"'
                ).fetchone()
            logos = []
            if "logo" in _column_names(con, _table(Company)):
                logos = [
                    str(logo)
                    for (logo,) in con.execute(
                        f'SELECT DISTINCT logo FROM "{_table(Company)}" '
                        "WHERE logo IS NOT NULL AND logo <> ''"
                    )
                ]
            sequences = {}
            if "sqlite_sequence" in tables:
                wanted = {_table(model) for model in MODELS}
                sequences = {
                    name: seq
                    for name, seq in con.execute("SELECT name, seq FROM sqlite_sequence")
                    if name in wanted and isinstance(seq, int)
                }
    except sqlite3.DatabaseError as exc:
        logger.warning("Could not read the old database: %s", exc)
        raise DataImportError(DAMAGED) from exc
    return OldDatabase(
        path=path,
        kind=kind,
        counts=counts,
        quote_dates={"first": _iso_utc(first), "last": _iso_utc(last)},
        logos=logos,
        sequences=sequences,
    )


def _refuse_newer(path: Path) -> None:
    """Stop at a file that has all our migrations and more that we lack.

    Unknown migrations alone are fine: other builds added some on the side.
    """
    with _read_only(path) as con:
        if "django_migrations" not in _table_names(con):
            raise DataProblem(NOT_UPDATED)
        applied = {
            name
            for (name,) in con.execute(
                "SELECT name FROM django_migrations WHERE app = 'backend'"
            )
        }
    loader = MigrationLoader(None)
    known = {name for app, name in loader.disk_migrations if app == "backend"}
    latest = {name for _, name in loader.graph.leaf_nodes("backend")}
    if latest <= applied and applied - known:
        raise DataProblem(NEWER)


def _migrate(folder: Path) -> None:
    """Run the normal migrations on the database in ``folder``."""
    # The other process must work on the copy only, with throwaway secrets.
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in {"SECRET_KEY", "AI_ENCRYPTION_KEY", "QUOTEX_HEALTH_TOKEN"}
    }
    env["QUOTEX_DATA_DIR"] = str(folder)
    env["PYTHONIOENCODING"] = "utf-8"
    if is_frozen():
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        command = [sys.executable, "--data-dir", str(folder), "manage"]
    else:
        command = [sys.executable, str(settings.RUNTIME_DIR / "manage.py")]
    try:
        done = subprocess.run(
            [*command, "migrate", "--noinput"],
            env=env,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=MIGRATE_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Could not update a copy of the old database: %s", exc)
        raise DataProblem(NOT_UPDATED) from exc
    if done.returncode != 0:
        logger.warning(
            "Updating a copy of the old database failed:\n%s", done.stderr[-4000:]
        )
        raise DataProblem(NOT_UPDATED)


def _read_later_version(old: OldDatabase) -> dict[str, list[dict]]:
    _refuse_newer(old.path)
    _migrate(old.path.parent)
    rows = {}
    with _read_only(old.path) as con:
        for model in MODELS:
            table, columns = _table(model), _columns(model)
            if not set(columns) <= _column_names(con, table):
                raise DataProblem(NOT_UPDATED)
            if con.execute(f'PRAGMA foreign_key_check("{table}")').fetchone():
                raise DataProblem("Some records in this file point to records that are missing.")
            names = ", ".join(f'"{column}"' for column in columns)
            rows[table] = [
                dict(zip(columns, values))
                for values in con.execute(f'SELECT {names} FROM "{table}" ORDER BY id')
            ]

    # Templates belong to a user, and the signed-in one takes them all over:
    # keep the latest change of each document type.
    latest = {}
    for preset in sorted(
        rows[_table(PrintPreset)], key=lambda row: (str(row["updated_at"]), row["id"])
    ):
        if preset["document_type"] in DOCUMENT_TYPES:
            latest[preset["document_type"]] = preset
    rows[_table(PrintPreset)] = list(latest.values())
    return rows


def _read_rows(old: OldDatabase) -> dict[str, list[dict]]:
    """Every copied table's rows, in the current columns."""
    try:
        if old.kind == "later":
            return _read_later_version(old)
        with _read_only(old.path) as con:
            problems = legacy_import.broken_links(con)
            if problems:
                raise DataProblem(*problems)
            return {
                **{_table(model): [] for model in MODELS},
                **legacy_import.read_rows(con),
            }
    except sqlite3.DatabaseError as exc:
        logger.warning("Could not read the old database: %s", exc)
        raise DataProblem(DAMAGED) from exc


# --------------------------------------------------------------------------- #
# Logos
# --------------------------------------------------------------------------- #
def _base_name(path) -> str:
    return str(path).replace("\\", "/").rsplit("/", 1)[-1]


def _logo_target(stored: str) -> str | None:
    """Where the app would keep this logo, whatever folder the file names."""
    try:
        return f"company_logos/{get_valid_filename(_base_name(stored))}"
    except SuspiciousFileOperation:
        return None


def _pictures(uploads, companies: list[dict]) -> dict:
    """The uploaded logos the old companies ask for, by lower-case file name."""
    needed = {_base_name(row["logo"]).casefold() for row in companies if row["logo"]}
    pictures = {}
    for upload in uploads:
        key = _base_name(upload.name).casefold()
        if key not in needed or key in pictures:
            continue
        try:
            forms.ImageField().clean(upload)
        except ValidationError as exc:
            raise DataImportError(
                f"{upload.name} is not a picture QuoteX can use. "
                "Choose another file, or leave this logo out."
            ) from exc
        pictures[key] = upload
    return pictures


def _store_logos(companies: list[dict], pictures: dict, storage, saved: list[str]) -> list[str]:
    """Point each company at its stored logo; return the names of those without."""
    stored: dict[str, str] = {}
    missing = []
    for company in companies:
        wanted = company["logo"]
        if not wanted:
            continue
        if wanted not in stored:
            target = _logo_target(wanted)
            picture = pictures.get(_base_name(wanted).casefold())
            if target and picture:
                picture.seek(0)
                saved.append(storage.save(target, picture))
                stored[wanted] = saved[-1]
            elif wanted == target and storage.exists(target):
                stored[wanted] = target
            else:
                stored[wanted] = ""
        company["logo"] = stored[wanted]
        if not company["logo"]:
            missing.append(company["name"])
    return missing


# --------------------------------------------------------------------------- #
# The live database
# --------------------------------------------------------------------------- #
def _live_counts() -> dict[str, int]:
    return {key: model.objects.count() for key, model in COUNTED.items()}


def _replaces_data(live: dict[str, int], rows: dict[str, list[dict]] | None) -> bool:
    """Whether loading deletes anything. Templates only go when the old file
    brings its own."""
    return any(live.values()) or bool(
        rows and rows[_table(PrintPreset)] and PrintPreset.objects.exists()
    )


def _backup() -> str:
    try:
        path = backup_sqlite_database(
            Path(connection.settings_dict["NAME"]), settings.BACKUPS_DIR
        )
    except (OSError, sqlite3.Error) as exc:
        logger.exception("Could not back up before loading old data")
        raise DataImportError(
            "QuoteX could not back up your current data, so it did not load anything. "
            "Check that the disk has free space."
        ) from exc
    return path.name


def _replace(cursor, rows: dict[str, list[dict]], sequences: dict[str, int]) -> None:
    models = [
        model for model in MODELS if model is not PrintPreset or rows[_table(model)]
    ]
    for model in reversed(models):
        cursor.execute(f'DELETE FROM "{_table(model)}"')
    for model in models:
        table, columns = _table(model), _columns(model)
        names = ", ".join(f'"{column}"' for column in columns)
        marks = ", ".join("?" for _ in columns)
        cursor.executemany(
            f'INSERT INTO "{table}" ({names}) VALUES ({marks})',
            [tuple(row[column] for column in columns) for row in rows[table]],
        )
        # New records continue after the old app's numbers, deleted ones included.
        last_id = max((row["id"] for row in rows[table]), default=0)
        cursor.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
        cursor.execute(
            "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)",
            (table, max(last_id, sequences.get(table, 0))),
        )
    for model in models:
        table = _table(model)
        count = cursor.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        broken = cursor.execute(f'PRAGMA foreign_key_check("{table}")').fetchone()
        if count != len(rows[table]) or broken:
            raise DataImportError("The loaded data did not pass the final check.")


def _write(old: OldDatabase, rows, pictures, owner, replace: bool) -> dict:
    for preset in rows[_table(PrintPreset)]:
        preset["owner_id"] = owner.pk
    storage = Company._meta.get_field("logo").storage
    saved: list[str] = []
    try:
        with transaction.atomic():
            live = _live_counts()
            backup = None
            if _replaces_data(live, rows):
                if not replace:
                    raise ReplaceNeeded(live)
                backup = _backup()
            old_logos = [
                company.logo.name for company in Company.objects.all() if company.logo
            ]
            missing = _store_logos(rows[_table(Company)], pictures, storage, saved)
            _replace(connection.connection.cursor(), rows, old.sequences)
            counts = _live_counts()
    except BaseException as exc:
        for name in saved:
            try:
                storage.delete(name)
            except OSError:
                logger.warning("Could not delete the logo %s", name, exc_info=True)
        if isinstance(exc, (sqlite3.Error, DjangoDatabaseError, OSError)):
            logger.exception("Loading old data failed")
            raise DataImportError("The data could not be loaded.") from exc
        raise
    return {
        "kind": old.kind,
        "counts": counts,
        "backup": backup,
        "missing_logos": missing,
        "old_logos": old_logos,
    }


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def preview(upload) -> dict:
    """What the file holds and what loading it would delete. Changes nothing."""
    with _uploaded_copy(upload) as path:
        old = _inspect(path)
        try:
            rows, problems = _read_rows(old), []
        except DataProblem as exc:
            rows, problems = None, exc.problems
    live = _live_counts()
    return {
        "kind": old.kind,
        "counts": old.counts,
        "quote_dates": old.quote_dates,
        "logos": sorted({_base_name(logo) for logo in old.logos}),
        "problems": problems,
        "live": live,
        "replaces": _replaces_data(live, rows),
    }


def load(upload, *, logos, owner, replace: bool) -> dict:
    """Replace the live business data with the file's, or change nothing.

    ``old_logos`` in the result are the logo files the replaced companies used.
    """
    if not _load_lock.acquire(blocking=False):
        raise LoadRunning
    try:
        with _uploaded_copy(upload) as path:
            old = _inspect(path)
            rows = _read_rows(old)
        pictures = _pictures(logos, rows[_table(Company)])
        return _write(old, rows, pictures, owner, replace)
    finally:
        _load_lock.release()
