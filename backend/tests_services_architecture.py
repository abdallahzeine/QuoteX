import ast
import json
import os
import subprocess
import sys
import textwrap
from importlib import import_module
from importlib.util import resolve_name
from pathlib import Path

from django.test import SimpleTestCase

from backend import services


BACKEND = Path(__file__).parent
# The public service API (PLAN.md section 5). Renaming or removing a name here is an API
# change: raise SERVICE_API_VERSION once an agent has been released.
EXPECTED_OPERATIONS = {
    "taxes": {
        "list_taxes", "get_tax", "create_tax", "update_tax", "set_tax_active", "delete_tax",
    },
    "customers": {
        "list_customers", "search_customers", "get_customer", "get_customer_profile",
        "create_customer", "update_customer", "delete_customer", "list_customer_actions",
        "create_customer_action", "update_customer_action", "delete_customer_action",
    },
    "companies": {
        "list_companies", "get_company", "get_company_stats", "create_company",
        "update_company", "delete_company",
    },
    "products": {
        "list_products", "search_products", "list_manufacturers", "get_product",
        "create_product", "create_products", "update_product", "delete_product",
        "delete_products",
    },
    "quotes": {
        "list_quotes", "get_quote", "quote_form_options", "create_quote", "update_quote",
        "set_quote_status", "delete_quote",
    },
    "sales_orders": {
        "list_sales_orders", "get_sales_order", "create_sales_order_from_quote",
        "set_sales_order_status", "revert_sales_order",
    },
    "delivery_notes": {
        "list_delivery_notes", "get_delivery_note", "create_delivery_note_from_sales_order",
        "create_delivery_note_from_quote", "mark_delivered", "mark_undelivered",
        "revert_delivery_note",
    },
    "invoices": {
        "list_invoices", "get_invoice", "create_invoice_from_sales_order",
        "create_invoice_from_delivery_note", "create_invoice_from_quote", "mark_invoice_paid",
        "mark_invoice_unpaid", "revert_invoice",
    },
    "dashboard": {"get_dashboard"},
    "print_templates": {
        "get_print_template", "get_factory_print_template", "save_print_template",
        "reset_print_template",
    },
}
EXPECTED_DOMAINS = tuple(EXPECTED_OPERATIONS)
ADAPTERS = (
    "tax", "customer", "company", "product", "quote",
    "sales_order", "delivery_note", "invoice", "dashboard", "print_preset",
)
WRITE_METHODS = {
    "save", "delete", "create", "update", "bulk_create", "bulk_update",
    "get_or_create", "update_or_create",
}


def _imports(tree, package):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            base = resolve_name(module, package)
            yield base
            yield from (f"{base}.{alias.name}" for alias in node.names)


def _is_from(module, packages):
    return any(module == package or module.startswith(package + ".") for package in packages)


class ServiceLayerTests(SimpleTestCase):
    def test_public_operations_are_exported(self):
        self.assertEqual(services.SERVICE_API_VERSION, 1)
        domains = [name for name in services.__all__ if name != "SERVICE_API_VERSION"]
        self.assertEqual(tuple(domains), EXPECTED_DOMAINS)
        exported = {}
        for name in domains:
            domain = import_module(f"backend.services.{name}")
            self.assertIsInstance(domain.__all__, tuple)
            self.assertEqual(len(domain.__all__), len(set(domain.__all__)))
            for operation in domain.__all__:
                self.assertTrue(callable(getattr(domain, operation)))
            exported[name] = set(domain.__all__)
        self.assertEqual(exported, EXPECTED_OPERATIONS)
        self.assertEqual(sum(map(len, EXPECTED_OPERATIONS.values())), 64)

    def test_payloads_have_no_service_or_adapter_dependencies(self):
        forbidden = (
            "rest_framework", "backend.views", "backend.services", "backend.api_errors", "agent",
        )
        sources = sorted((BACKEND / "payloads").glob("*.py"))
        self.assertTrue(sources)
        for source in sources:
            tree = ast.parse(source.read_text(encoding="utf-8"))
            imports = list(_imports(tree, "backend.payloads"))
            with self.subTest(payload=source.name):
                self.assertEqual([name for name in imports if _is_from(name, forbidden)], [])

    def test_package_import_is_light_and_never_loads_tkinter(self):
        # A fresh interpreter: this test process has already imported every domain.
        # PyInstaller's collect_submodules imports the package without django.setup(),
        # so the package import itself must not load models.
        script = textwrap.dedent("""
            import importlib, json, sys
            import backend.services as services
            result = {"models_loaded_by_import": "backend.models" in sys.modules}
            import django
            django.setup()
            domains = [name for name in services.__all__ if name != "SERVICE_API_VERSION"]
            result["domains"] = domains
            result["same_modules"] = all(
                getattr(services, name) is importlib.import_module(f"backend.services.{name}")
                for name in domains
            )
            result["listed_by_dir"] = set(services.__all__) <= set(dir(services))
            try:
                services.legacy_import
                result["legacy_by_attribute"] = True
            except AttributeError:
                result["legacy_by_attribute"] = False
            result["tkinter"] = "tkinter" in sys.modules
            result["legacy_loaded"] = "backend.services.legacy_import" in sys.modules
            print(json.dumps(result))
        """)
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "main.settings"}
        completed = subprocess.run(
            [sys.executable, "-c", script], cwd=BACKEND.parent, env=env,
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout.strip().splitlines()[-1])
        self.assertEqual(result, {
            "models_loaded_by_import": False,
            "domains": list(EXPECTED_DOMAINS),
            "same_modules": True,
            "listed_by_dir": True,
            "legacy_by_attribute": False,
            "tkinter": False,
            "legacy_loaded": False,
        })

    def test_services_have_no_adapter_dependencies(self):
        forbidden = ("rest_framework", "backend.views", "backend.payloads", "agent")
        for source in (BACKEND / "services").glob("*.py"):
            if source.name.startswith("legacy_"):
                continue
            tree = ast.parse(source.read_text(encoding="utf-8"))
            imports = list(_imports(tree, "backend.services"))
            with self.subTest(service=source.name):
                self.assertFalse([name for name in imports if _is_from(name, forbidden)])

    def test_adapters_use_only_public_service_modules(self):
        sources = [BACKEND / "views" / f"api_{adapter}_views.py" for adapter in ADAPTERS]
        sources.append(BACKEND / "views" / "_request.py")
        for source in sources:
            tree = ast.parse(source.read_text(encoding="utf-8"))
            private = [
                name for name in _imports(tree, "backend.views")
                if _is_from(name, ("backend.services",))
                and any(part.startswith("_") for part in name.split(".")[2:])
            ]
            with self.subTest(view=source.name):
                self.assertEqual(private, [])

    def test_adapters_do_not_import_models_or_write_to_the_orm(self):
        forbidden = ("backend.models", "backend.forms", "backend.froms", "django.db")
        for adapter in ADAPTERS:
            source = BACKEND / "views" / f"api_{adapter}_views.py"
            tree = ast.parse(source.read_text(encoding="utf-8"))
            imports = list(_imports(tree, "backend.views"))
            writes = [
                node.lineno for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in WRITE_METHODS
            ]
            with self.subTest(view=source.name):
                self.assertFalse([name for name in imports if _is_from(name, forbidden)])
                self.assertEqual(writes, [])
