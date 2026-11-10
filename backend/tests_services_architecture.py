import ast
from importlib import import_module
from importlib.util import resolve_name
from pathlib import Path

from django.test import SimpleTestCase

from backend import services


BACKEND = Path(__file__).parent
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
        operations = set()
        for name in domains:
            domain = import_module(f"backend.services.{name}")
            self.assertEqual(len(domain.__all__), len(set(domain.__all__)))
            for operation in domain.__all__:
                self.assertTrue(callable(getattr(domain, operation)))
                operations.add((name, operation))
        self.assertEqual(len(domains), len(ADAPTERS))
        self.assertEqual(len(operations), 64)

    def test_services_have_no_adapter_dependencies(self):
        forbidden = ("rest_framework", "backend.views", "backend.payloads", "agent")
        for source in (BACKEND / "services").glob("*.py"):
            if source.name.startswith("legacy_"):
                continue
            tree = ast.parse(source.read_text(encoding="utf-8"))
            imports = list(_imports(tree, "backend.services"))
            with self.subTest(service=source.name):
                self.assertFalse([name for name in imports if _is_from(name, forbidden)])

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
