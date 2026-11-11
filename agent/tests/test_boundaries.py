"""Import boundaries (SPEC 2, 6.4, 9.2, 17 "Boundaries").

- Only ``agent/tools/erp/`` imports ``backend``, and only ``backend.services`` and
  ``backend.payloads``. Tests may use the same public surface to set up ERP records and
  to read ``__all__`` for the coverage contract; nothing in ``agent`` imports
  ``backend.models``, ``backend.views`` or ``backend.forms``.
- ``backend`` and ``main`` never import ``agent`` (string references such as
  ``INSTALLED_APPS`` and ``include("agent.api.urls")`` are fine).
- LangChain and the openai SDK are imported only under ``agent/llm/``; the MCP SDK and
  asyncio only under ``agent/mcp/``.

Imports are found with ``ast``: ``import x``, ``from x import y`` (as ``x.y``) and
``importlib.import_module("x")`` with a literal name.
"""

import ast
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

ROOT = Path(settings.BASE_DIR)
AGENT = ROOT / "agent"
PUBLIC_SERVICE_SURFACE = ("backend.services", "backend.payloads")
LIBRARY_HOMES = {
    "langchain_core": "agent/llm/", "langchain_openai": "agent/llm/", "openai": "agent/llm/",
    "mcp": "agent/mcp/", "asyncio": "agent/mcp/",
}


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call) and _is_import_module(node):
            found.add(node.args[0].value)
    return found


def _is_import_module(node: ast.Call) -> bool:
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    return (name == "import_module" and node.args and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str))


def python_files(folder: Path):
    return sorted(path for path in folder.rglob("*.py") if "__pycache__" not in path.parts)


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def within(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


class BoundaryTests(SimpleTestCase):
    def violations(self, folder, rule):
        found = []
        for path in python_files(folder):
            for module in sorted(imported_modules(path)):
                message = rule(relative(path), module)
                if message:
                    found.append(f"{relative(path)} imports {module}: {message}")
        return found

    def test_only_tools_erp_imports_backend_and_only_its_public_surface(self):
        def rule(path, module):
            if not within(module, "backend"):
                return None
            if not path.startswith(("agent/tools/erp/", "agent/tests/")):
                return "only agent/tools/erp/ may import backend"
            if module in ("backend", *PUBLIC_SERVICE_SURFACE) or any(
                    within(module, surface) for surface in PUBLIC_SERVICE_SURFACE):
                return None
            return "only backend.services and backend.payloads are public"

        self.assertEqual(self.violations(AGENT, rule), [])

    def test_backend_and_main_never_import_agent(self):
        def rule(path, module):
            return "the app must not depend on the agent" if within(module, "agent") else None

        self.assertEqual(self.violations(ROOT / "backend", rule)
                         + self.violations(ROOT / "main", rule), [])

    def test_third_party_libraries_stay_in_their_package(self):
        def rule(path, module):
            for library, home in LIBRARY_HOMES.items():
                if within(module, library) and not path.startswith((home, "agent/tests/")):
                    return f"{library} belongs in {home}"
            return None

        self.assertEqual(self.violations(AGENT, rule), [])


class ScannerTests(SimpleTestCase):
    """The scanner itself, so a passing boundary test means something."""

    def scan(self, source):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "probe.py"
        path.write_text(source, encoding="utf-8")
        return imported_modules(path)

    def test_finds_every_import_form(self):
        modules = self.scan(
            "import backend.models\n"
            "from backend import views\n"
            "from backend.forms.tax_forms import tax_form\n"
            "from . import support\n"
            "import importlib\n"
            "importlib.import_module('backend.models')\n"
            "def f():\n    from agent.models import Run\n")
        self.assertTrue({"backend.models", "backend.views", "backend.forms.tax_forms",
                         "backend.forms.tax_forms.tax_form", "agent.models"} <= modules)
        self.assertNotIn("support", modules)
