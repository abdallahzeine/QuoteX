"""Loading an old QuoteX database (Settings → Load old data).

Every old database here is made up and built in a temporary folder.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from backend.models import (
    Company,
    Coustomer,
    DeliveryNote,
    PrintPreset,
    Product,
    Quote,
    QuoteItem,
    Tax,
    UserAISettings,
)
from backend.print_presets.defaults import get_factory_default
from backend.services import data_import

PREVIEW = "/api/data-import/preview/"
LOAD = "/api/data-import/"
PASSWORD = "a-long-test-password"

# QuoteX 0.2: no quote status, no snapshots. Quote 3 was deleted again, so its
# number is used up.
OLD_02 = """
CREATE TABLE backend_company (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name, email, phone, tax_code,
    commercial_registration, street, building, area, post_code, add_no, country,
    city, short_address, website, logo, is_active, created_at, updated_at, terms);
CREATE TABLE backend_tax (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name, rate, description, is_active,
    created_at, updated_at);
CREATE TABLE backend_product (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name, description, manfacturer,
    model_number, cost_price, selling_price, product_type);
CREATE TABLE backend_coustomer (id INTEGER PRIMARY KEY AUTOINCREMENT, name, phone);
CREATE TABLE backend_quote (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at, quote_date,
    customer_profile_id, tax_rate, tax_profile_id, company_profile_id);
CREATE TABLE backend_quoteitem (
    id INTEGER PRIMARY KEY AUTOINCREMENT, unit_price, quantity, total_price,
    product_id, quote_id);

INSERT INTO backend_company VALUES (
    1, 'Sample Trading', 'sales@sample.example', '123', 'TX1', 'CR1', 'Main', '5',
    'West', '99999', '9', 'Land', 'City', 'LC1', 'https://sample.example',
    'company_logos/first.png', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00',
    'Sample terms');
INSERT INTO backend_company VALUES (
    2, 'Second Sample', '', '', '', '', '', '', '', '', '', '', '', '', '',
    '../../second logo.png', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '');
INSERT INTO backend_tax VALUES (
    1, 'VAT 15', 0.15, '', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00');
INSERT INTO backend_tax VALUES (
    2, 'Paused tax', 0.2, '', 0, '2026-01-01 00:00:00', '2026-01-01 00:00:00');
INSERT INTO backend_product VALUES (1, 'Pump', NULL, 'MakerA', 'P-1', 10, 50, NULL);
INSERT INTO backend_product VALUES (
    2, 'Seal', 'Rubber ring' || char(10) || 'oil proof', '', '', 1, 2, '');
INSERT INTO backend_coustomer VALUES (1, 'Sample Client', '777');
INSERT INTO backend_quote VALUES (
    1, '2026-01-01 00:00:00', '2026-01-01 10:00:00', 1, 0.1, 1, 1);
INSERT INTO backend_quote VALUES (
    2, '2026-03-02 00:00:00', '2026-03-02 10:00:00', 1, 0.05, 2, NULL);
INSERT INTO backend_quote VALUES (
    3, '2026-03-03 00:00:00', '2026-03-03 10:00:00', 1, 0, NULL, NULL);
INSERT INTO backend_quoteitem VALUES (1, 50, 2, 100, 1, 1);
INSERT INTO backend_quoteitem VALUES (2, 50, 2, 100, 1, 2);
DELETE FROM backend_quote WHERE id = 3;
"""


def make_old_02(path: Path, extra_sql: str = "") -> Path:
    with closing(sqlite3.connect(path)) as con:
        con.executescript(OLD_02 + extra_sql)
    return path


def upload(path: Path) -> SimpleUploadedFile:
    return SimpleUploadedFile("db.sqlite3", path.read_bytes())


def picture(name: str) -> SimpleUploadedFile:
    buffer = BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class LoadingMixin:
    """A signed-in user, and media, backups and old files in temporary folders."""

    def setUp(self):
        super().setUp()
        self.folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.media = self.folder / "media"
        self.backups = self.folder / "backups"
        self.enterContext(
            override_settings(MEDIA_ROOT=self.media, BACKUPS_DIR=self.backups)
        )
        self.user = User.objects.create_user(username="owner", password=PASSWORD)
        self.client = APIClient()
        self.client.login(username="owner", password=PASSWORD)

    def preview(self, path: Path):
        return self.client.post(PREVIEW, {"database": upload(path)}, format="multipart")

    def load(self, path: Path, *, logos=(), replace=False):
        data = {"database": upload(path), "logos": list(logos)}
        if replace:
            data["replace"] = "true"
        return self.client.post(LOAD, data, format="multipart")

    def media_files(self) -> dict[str, bytes]:
        return {
            file.relative_to(self.media).as_posix(): file.read_bytes()
            for file in self.media.rglob("*")
            if file.is_file()
        }


class Version02Tests(LoadingMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.old = make_old_02(self.folder / "db.sqlite3")

    def test_preview_describes_the_file_and_changes_nothing(self):
        body = self.preview(self.old).json()

        self.assertEqual(body["kind"], "0.2")
        self.assertEqual(
            body["counts"],
            {
                "quotes": 2,
                "delivery_notes": 0,
                "products": 2,
                "customers": 1,
                "companies": 2,
                "taxes": 2,
            },
        )
        self.assertEqual(
            body["quote_dates"],
            {"first": "2026-01-01T10:00:00+00:00", "last": "2026-03-02T10:00:00+00:00"},
        )
        self.assertEqual(body["logos"], ["first.png", "second logo.png"])
        self.assertEqual(body["problems"], [])
        self.assertEqual(set(body["live"].values()), {0})
        self.assertFalse(body["replaces"])
        self.assertFalse(Quote.objects.exists())

    def test_load_copies_the_data_with_the_details_of_each_quote(self):
        original = self.old.read_bytes()

        response = self.load(self.old)

        self.assertEqual(response.status_code, 200, response.json())
        body = response.json()
        self.assertEqual(body["counts"]["quotes"], 2)
        self.assertEqual(body["counts"]["companies"], 2)
        self.assertIsNone(body["backup"])
        self.assertEqual(body["missing_logos"], ["Sample Trading", "Second Sample"])
        self.assertFalse(Company.objects.exclude(logo="").exists())

        first, second = Quote.objects.order_by("id")
        self.assertEqual(first.customer_name, "Sample Client")
        self.assertEqual(first.customer_phone, "777")
        self.assertEqual(first.company_snapshot["name"], "Sample Trading")
        self.assertEqual(first.company_snapshot["terms"], "Sample terms")
        # An active tax profile's rate was the effective one.
        self.assertEqual(first.tax_rate, Decimal("0.15"))
        self.assertEqual(first.tax_name, "VAT 15")
        self.assertEqual(first.total(), Decimal("115.00"))
        item = first.items.get()
        self.assertEqual(
            (item.product_name, item.product_model_number, item.product_manufacturer),
            ("Pump", "P-1", "MakerA"),
        )
        self.assertEqual(item.cost_price, Decimal("10"))
        # A paused one left the quote's own rate.
        self.assertIsNone(second.company_snapshot)
        self.assertEqual(second.tax_rate, Decimal("0.05"))
        self.assertEqual(second.tax_name, "")
        self.assertEqual(second.total(), Decimal("105.00"))
        # The deleted quote's number is not handed out again.
        new = Quote.objects.create(customer_profile=Coustomer.objects.get())
        self.assertEqual(new.id, 4)
        self.assertEqual(self.old.read_bytes(), original)

    def test_lines_take_their_products_description(self):
        old = make_old_02(
            self.folder / "seals.sqlite3",
            "UPDATE backend_quoteitem SET product_id = 2 WHERE id = 2;",
        )

        self.assertEqual(self.load(old).status_code, 200)

        self.assertEqual(
            list(QuoteItem.objects.order_by("id").values_list("product_description", flat=True)),
            ["", "Rubber ring\noil proof"],
        )

    def test_cost_stored_on_a_line_is_kept(self):
        old = make_old_02(
            self.folder / "costs.sqlite3",
            "ALTER TABLE backend_quoteitem ADD COLUMN cost_price;"
            "UPDATE backend_quoteitem SET cost_price = 7;",
        )

        self.assertEqual(self.load(old).status_code, 200)

        self.assertEqual(set(QuoteItem.objects.values_list("cost_price", flat=True)), {7})

    def test_broken_links_are_listed_and_nothing_is_loaded(self):
        old = make_old_02(
            self.folder / "broken.sqlite3",
            "INSERT INTO backend_quoteitem VALUES (3, 1, 1, 1, 99, 1);",
        )
        problem = "1 quote lines point to a product that is not in the file."

        preview = self.preview(old)
        response = self.load(old)

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["problems"], [problem])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": f"{problem} Nothing was changed."})
        self.assertFalse(Product.objects.exists())

    def test_chosen_logos_are_saved_in_the_logo_folder(self):
        response = self.load(
            self.old, logos=[picture("FIRST.PNG"), picture("second logo.png")]
        )

        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["missing_logos"], [])
        # The old file's "../../" goes nowhere.
        self.assertEqual(
            list(Company.objects.order_by("id").values_list("logo", flat=True)),
            ["company_logos/first.png", "company_logos/second_logo.png"],
        )
        self.assertEqual(
            sorted(self.media_files()),
            ["company_logos/first.png", "company_logos/second_logo.png"],
        )
        self.assertFalse((self.folder / "second_logo.png").exists())

    def test_logo_already_in_the_media_folder_is_kept(self):
        (self.media / "company_logos").mkdir(parents=True)
        (self.media / "company_logos" / "first.png").write_bytes(b"there already")

        response = self.load(self.old)

        self.assertEqual(response.json()["missing_logos"], ["Second Sample"])
        self.assertEqual(Company.objects.get(id=1).logo.name, "company_logos/first.png")
        self.assertEqual(
            self.media_files(), {"company_logos/first.png": b"there already"}
        )

    def test_a_logo_that_is_not_a_picture_stops_the_load(self):
        response = self.load(
            self.old, logos=[SimpleUploadedFile("first.png", b"not a picture")]
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("first.png is not a picture", response.json()["detail"])
        self.assertFalse(Company.objects.exists())
        self.assertEqual(self.media_files(), {})

    def test_files_that_are_not_a_sound_quotex_database_are_refused(self):
        text = self.folder / "notes.txt"
        text.write_bytes(b"just text")
        empty = self.folder / "empty.sqlite3"
        empty.write_bytes(b"")
        other = self.folder / "other.sqlite3"
        with closing(sqlite3.connect(other)) as con:
            con.executescript("CREATE TABLE something (id INTEGER)")
        damaged = self.folder / "damaged.sqlite3"
        damaged.write_bytes(self.old.read_bytes()[:3000])
        missing_column = make_old_02(
            self.folder / "short.sqlite3",
            "ALTER TABLE backend_company DROP COLUMN terms;",
        )

        for path, message in [
            (text, "not a database file"),
            (empty, "not a database file"),
            (other, "not from QuoteX"),
            (damaged, "damaged"),
            (missing_column, "not from QuoteX"),
        ]:
            for url in (PREVIEW, LOAD):
                with self.subTest(file=path.name, url=url):
                    response = self.client.post(
                        url, {"database": upload(path)}, format="multipart"
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(message, response.json()["detail"])
        self.assertFalse(Company.objects.exists())

    def test_a_database_has_to_be_chosen(self):
        for url in (PREVIEW, LOAD):
            response = self.client.post(url, {}, format="multipart")
            self.assertEqual(response.status_code, 400)
            self.assertIn("Choose the database file", response.json()["detail"])

    def test_only_one_load_at_a_time(self):
        with data_import._load_lock:
            response = self.load(self.old)

        self.assertEqual(response.status_code, 409)
        self.assertIn("already being loaded", response.json()["detail"])
        self.assertEqual(self.load(self.old).status_code, 200)

    def test_needs_sign_in_and_the_csrf_token(self):
        signed_out = APIClient()
        forged = APIClient(enforce_csrf_checks=True)
        forged.login(username="owner", password=PASSWORD)
        for client in (signed_out, forged):
            for url in (PREVIEW, LOAD):
                response = client.post(
                    url, {"database": upload(self.old)}, format="multipart"
                )
                self.assertEqual(response.status_code, 403)
        self.assertFalse(Quote.objects.exists())


@contextmanager
def database_file(path: Path):
    """Point Django's default connection at a database file for a while."""
    wrapper = connections["default"]
    saved_settings = connections.settings["default"]
    saved_wrapper = dict(wrapper.settings_dict)
    saved_connection = wrapper.connection
    connections.settings["default"] = {**saved_settings, "NAME": str(path)}
    wrapper.settings_dict.update(NAME=str(path))
    # The in-memory test database stays open and is put back afterwards.
    wrapper.connection = None
    try:
        yield
    finally:
        wrapper.close()
        connections.settings["default"] = saved_settings
        wrapper.settings_dict.clear()
        wrapper.settings_dict.update(saved_wrapper)
        wrapper.connection = saved_connection


class ReplaceTests(LoadingMixin, TransactionTestCase):
    """The live database is a real file here, so that it can be backed up."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.migrated = Path(folder.name, "migrated.sqlite3")
        with database_file(cls.migrated):
            call_command("migrate", verbosity=0)

    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.live = folder / "live.sqlite3"
        shutil.copy(self.migrated, self.live)
        self.enterContext(database_file(self.live))
        super().setUp()
        self.old = make_old_02(self.folder / "db.sqlite3")

        (self.media / "company_logos").mkdir(parents=True)
        (self.media / "company_logos" / "live.png").write_bytes(b"live logo")
        company = Company.objects.create(name="Live Co", logo="company_logos/live.png")
        customer = Coustomer.objects.create(name="Live Client")
        product = Product.objects.create(name="Live part", cost_price=1, selling_price=2)
        Tax.objects.create(name="Live tax", rate=Decimal("0.05"))
        quote = Quote.objects.create(customer_profile=customer, company_profile=company)
        QuoteItem.objects.create(
            quote=quote, product=product, quantity=1, unit_price=2, total_price=2
        )
        note = DeliveryNote.objects.create(delivery_number="DN-2026-0001", quote=quote)
        note.items.create(product=product, quantity=1)
        PrintPreset.objects.create(
            owner=self.user, document_type="quote", config={"mine": True}
        )
        UserAISettings.objects.create(user=self.user, encrypted_api_key="secret-token")

    def dump(self, *tables) -> dict[str, list]:
        with connection.cursor() as cursor:
            tables = tables or connection.introspection.table_names(cursor)
            result = {}
            for table in tables:
                cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
                result[table] = cursor.fetchall()
        return result

    def test_replacing_needs_the_confirmation_flag(self):
        before = self.dump()

        preview = self.preview(self.old).json()
        response = self.load(self.old)

        self.assertTrue(preview["replaces"])
        self.assertEqual(response.status_code, 409)
        body = response.json()
        self.assertEqual(body["code"], "replace_needed")
        self.assertEqual(
            body["live"],
            {
                "quotes": 1,
                "delivery_notes": 1,
                "products": 1,
                "customers": 1,
                "companies": 1,
                "taxes": 1,
            },
        )
        self.assertEqual(self.dump(), before)
        self.assertFalse(self.backups.exists())

    def test_replace_backs_up_and_leaves_accounts_and_ai_settings(self):
        kept = ("auth_user", "django_session", "backend_useraisettings")
        before = self.dump(*kept)

        response = self.load(self.old, replace=True)

        self.assertEqual(response.status_code, 200, response.json())
        backup = self.backups / response.json()["backup"]
        with closing(sqlite3.connect(backup)) as con:
            self.assertEqual(
                con.execute("SELECT name FROM backend_company").fetchall(), [("Live Co",)]
            )
        self.assertEqual(
            list(Company.objects.order_by("id").values_list("name", flat=True)),
            ["Sample Trading", "Second Sample"],
        )
        self.assertEqual(Quote.objects.count(), 2)
        self.assertFalse(DeliveryNote.objects.exists())
        # The old file has no templates, so the live one stays.
        self.assertEqual(PrintPreset.objects.get().config, {"mine": True})
        # No company uses the old logo any more.
        self.assertEqual(self.media_files(), {})
        self.assertEqual(self.dump(*kept), before)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_a_failure_after_writing_changes_nothing(self):
        before, files = self.dump(), self.media_files()
        replace = data_import._replace

        def fail_after(*args):
            replace(*args)
            self.assertEqual(Company.objects.count(), 2)
            self.assertIn("company_logos/first.png", self.media_files())
            raise sqlite3.OperationalError("disk I/O error")

        with (
            patch.object(data_import, "_replace", fail_after),
            self.assertLogs(data_import.logger, "ERROR"),
        ):
            response = self.load(self.old, logos=[picture("first.png")], replace=True)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"detail": "The data could not be loaded. Nothing was changed."},
        )
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.media_files(), files)

    def test_rows_the_database_refuses_change_nothing(self):
        old = make_old_02(
            self.folder / "negative.sqlite3",
            "UPDATE backend_quoteitem SET quantity = -1 WHERE id = 2;",
        )
        before = self.dump()

        with self.assertLogs(data_import.logger, "ERROR"):
            response = self.load(old, replace=True)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.dump(), before)

    def test_nothing_is_loaded_without_a_backup(self):
        before = self.dump()

        with (
            patch.object(
                data_import, "backup_sqlite_database", side_effect=OSError("disk full")
            ),
            self.assertLogs(data_import.logger, "ERROR"),
        ):
            response = self.load(self.old, replace=True)

        self.assertEqual(response.status_code, 400)
        self.assertIn("could not back up", response.json()["detail"])
        self.assertEqual(self.dump(), before)


class LaterVersionTests(LoadingMixin, TestCase):
    """A later version's file, made by stopping the migrations at 0040."""

    @classmethod
    def setUpClass(cls):
        # Built before Django opens the class transaction, so a failure here
        # does not leave it open for the tests that follow.
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        subprocess.run(
            [
                sys.executable,
                str(settings.RUNTIME_DIR / "manage.py"),
                "migrate",
                "backend",
                "0040",
                "--noinput",
            ],
            env={**os.environ, "QUOTEX_DATA_DIR": folder.name},
            capture_output=True,
            check=True,
        )
        cls.template = Path(folder.name, "db.sqlite3")
        cls.year = timezone.localdate().year
        cls._fill(cls.template)
        super().setUpClass()

    @classmethod
    def _fill(cls, path: Path):
        now = "2026-02-01 10:00:00"
        with closing(sqlite3.connect(path)) as con, con:

            def insert(table, **row):
                marks = ", ".join("?" for _ in row)
                con.execute(
                    f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})",
                    tuple(row.values()),
                )

            for user_id, name in [(5, "old-owner"), (6, "old-helper")]:
                insert(
                    "auth_user",
                    id=user_id,
                    username=name,
                    password="!",
                    last_login=now,
                    first_name="",
                    last_name="",
                    email="",
                    is_superuser=0,
                    is_staff=0,
                    is_active=1,
                    date_joined=now,
                )
            insert(
                "backend_company",
                id=3,
                name="Later Co",
                logo="company_logos/later.png",
                is_active=1,
                created_at=now,
                updated_at=now,
            )
            insert(
                "backend_tax",
                id=4,
                name="VAT",
                rate=0.15,
                is_active=1,
                created_at=now,
                updated_at=now,
            )
            insert("backend_coustomer", id=2, name="Later Client", phone="555")
            insert(
                "backend_product",
                id=8,
                name="Valve",
                description="Brass valve",
                manfacturer="Maker",
                model_number="V-8",
                product_type="",
                cost_price=10,
                selling_price=20,
            )
            for quote_id in (5, 6, 9):
                insert(
                    "backend_quote",
                    id=quote_id,
                    company_profile_id=3,
                    customer_profile_id=2,
                    tax_profile_id=4,
                    tax_rate=0.15,
                    status="active",
                    quote_date=now,
                    created_at=now,
                )
                insert(
                    "backend_quoteitem",
                    quote_id=quote_id,
                    product_id=8,
                    quantity=3,
                    unit_price=20,
                    cost_price=10,
                    total_price=60,
                )
            con.execute("DELETE FROM backend_quoteitem WHERE quote_id = 9")
            con.execute("DELETE FROM backend_quote WHERE id = 9")
            insert(
                "backend_deliverynote",
                id=1,
                delivery_number=f"DN-{cls.year}-0002",
                quote_id=5,
                status="delivered",
                received_by="Sam",
                created_at=now,
            )
            insert(
                "backend_deliverynoteitem",
                delivery_note_id=1,
                product_id=8,
                quantity=3,
            )
            insert("backend_documentcounter", doc_type="DN", year=cls.year, last_seq=2)
            for owner, changed, title in [
                (5, "2026-01-01 00:00:00", "Older title"),
                (6, "2026-02-01 00:00:00", "Newer title"),
            ]:
                config = get_factory_default("quote")
                config["title"] = title
                # Old templates had no description column.
                config["item_columns"] = [
                    column
                    for column in config["item_columns"]
                    if column["id"] != "description"
                ]
                # Nor a discount line, and they still offered a reference.
                del config["fields"]["totals.discount"]
                config["fields"]["doc.reference"] = {"visible": True, "label": "Ref"}
                insert(
                    "backend_printpreset",
                    owner_id=owner,
                    document_type="quote",
                    config=json.dumps(config),
                    config_version=config["version"],
                    created_at=changed,
                    updated_at=changed,
                )
            # A delivery note template that still has money on it.
            note = get_factory_default("delivery_note")
            del note["receiver_line"]
            note["title"] = "My note"
            note["currency"] = "SAR"
            note["sections"].insert(3, {"id": "totals", "visible": True})
            note["fields"]["totals.total"] = {"visible": True, "label": "Total"}
            note["item_columns"].append(
                {"id": "unit_price", "visible": True, "label": "Price"}
            )
            insert(
                "backend_printpreset",
                owner_id=6,
                document_type="delivery_note",
                config=json.dumps(note),
                config_version=note["version"],
                created_at=now,
                updated_at=now,
            )
            # What another build left behind.
            insert(
                "django_migrations",
                app="backend",
                name="0041_decimal_tax_rate_defaults",
                applied=now,
            )
            con.execute("CREATE TABLE _dec_probe (value)")

    def copy_of_old(self, sql: str = "", folder: str = "") -> Path:
        target = self.folder / folder
        target.mkdir(exist_ok=True)
        path = Path(shutil.copy(self.template, target / "db.sqlite3"))
        with closing(sqlite3.connect(path)) as con:
            con.executescript(sql)
        return path

    def test_loads_it_from_a_temporary_folder_with_an_arabic_name(self):
        old = self.copy_of_old()
        original = old.read_bytes()
        temporary = self.folder / "مجلد مؤقت # 100%"
        temporary.mkdir()
        run = subprocess.run

        with (
            patch("tempfile.tempdir", str(temporary)),
            patch.dict(os.environ, SECRET_KEY="live-key", AI_ENCRYPTION_KEY="live-ai"),
            patch.object(data_import.subprocess, "run", side_effect=run) as spy,
        ):
            preview = self.preview(old)
            response = self.load(old, logos=[picture("later.png")])

        self.assertEqual(preview.status_code, 200, preview.json())
        self.assertEqual(preview.json()["kind"], "later")
        self.assertEqual(preview.json()["problems"], [])
        self.assertEqual(preview.json()["logos"], ["later.png"])
        self.assertEqual(
            preview.json()["counts"],
            {
                "quotes": 2,
                "delivery_notes": 1,
                "products": 1,
                "customers": 1,
                "companies": 1,
                "taxes": 1,
            },
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["counts"], preview.json()["counts"])
        # The other process gets neither secret, and the copies are gone.
        for call in spy.call_args_list:
            self.assertNotIn("SECRET_KEY", call.kwargs["env"])
            self.assertNotIn("AI_ENCRYPTION_KEY", call.kwargs["env"])
        self.assertEqual(list(temporary.iterdir()), [])
        self.assertEqual(old.read_bytes(), original)

        self.assertEqual(Company.objects.get().logo.name, "company_logos/later.png")
        quote = Quote.objects.get(id=5)
        self.assertEqual(quote.customer_name, "Later Client")
        self.assertEqual(quote.total(), Decimal("69.00"))
        self.assertEqual(quote.items.get().product_name, "Valve")
        note = DeliveryNote.objects.get()
        self.assertEqual((note.quote_id, note.received_by), (5, "Sam"))
        # Templates gain the discount line and lose what cannot print.
        self.assertEqual(PrintPreset.objects.count(), 2)
        for kind, title in [("quote", "Newer title"), ("delivery_note", "My note")]:
            preset = PrintPreset.objects.get(document_type=kind)
            self.assertEqual(preset.owner, self.user)
            self.assertEqual(preset.config, get_factory_default(kind) | {"title": title})
        self.assertEqual(quote.items.get().product_description, "Brass valve")
        self.assertEqual(note.items.get().product_description, "Brass valve")
        self.assertEqual(User.objects.count(), 1)

        # New documents carry on from the old app's numbers.
        created = self.client.post(
            "/api/quotes/",
            {
                "customer": 2,
                "company_profile": 3,
                "tax_profile": 4,
                "items": [
                    {"product": 8, "unit_price": "20", "cost_price": "10", "quantity": 1}
                ],
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.json())
        self.assertEqual(created.json()["id"], 10)
        delivery = self.client.post("/api/quotes/10/convert-to-delivery-note/")
        self.assertEqual(
            delivery.json()["delivery_number"], f"DN-{self.year}-0003", delivery.json()
        )

    def test_a_file_that_cannot_be_updated_changes_nothing(self):
        old = self.copy_of_old(
            "INSERT INTO backend_deliverynote "
            "(delivery_number, status, received_by, created_at) "
            "VALUES ('DN-2026-0009', 'pending', '', '2026-01-01');"
        )

        with self.assertLogs(data_import.logger, "WARNING"):
            preview = self.preview(old)

        self.assertEqual(preview.json()["problems"], [data_import.NOT_UPDATED])
        self.assertEqual(preview.json()["counts"]["delivery_notes"], 2)
        with self.assertLogs(data_import.logger, "WARNING"):
            response = self.load(old)
        self.assertEqual(response.status_code, 400)
        self.assertIn(data_import.NOT_UPDATED, response.json()["detail"])
        self.assertFalse(Company.objects.exists())

    def test_a_newer_version_is_refused(self):
        loader = data_import.MigrationLoader(None)
        applied = [name for app, name in loader.disk_migrations if app == "backend"]
        old = self.copy_of_old(
            "".join(
                "INSERT INTO django_migrations (app, name, applied) "
                f"VALUES ('backend', '{name}', '2026-01-01');"
                for name in [*applied, "9999_from_the_future"]
            )
        )

        with patch.object(data_import.subprocess, "run") as run:
            preview = self.preview(old)
            response = self.load(old)

        run.assert_not_called()
        self.assertEqual(preview.json()["problems"], [data_import.NEWER])
        self.assertEqual(response.status_code, 400)
        self.assertIn(data_import.NEWER, response.json()["detail"])
        self.assertFalse(Company.objects.exists())

    def test_the_installed_app_migrates_with_its_own_program(self):
        old = self.copy_of_old()
        failed = subprocess.CompletedProcess([], 1, stdout="", stderr="boom")

        with (
            patch.object(data_import, "is_frozen", return_value=True),
            patch.object(data_import.subprocess, "run", return_value=failed) as run,
            self.assertLogs(data_import.logger, "WARNING"),
        ):
            self.preview(old)

        command = run.call_args.args[0]
        folder = run.call_args.kwargs["env"]["QUOTEX_DATA_DIR"]
        self.assertEqual(
            command,
            [sys.executable, "--data-dir", folder, "manage", "migrate", "--noinput"],
        )
