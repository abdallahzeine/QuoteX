"""Declared contracts: modules import, tool schemas and the service coverage rule
(SPEC 8.3, 17 "Tool coverage" and "Tool schemas")."""

import importlib
import inspect
import pkgutil

from django.test import SimpleTestCase
from jsonschema import Draft202012Validator

import agent
from agent.tools import memory_tools, skill_tools
from agent.tools.base import TOOL_NAME_PATTERN, Risk, Tool
from agent.tools.erp import ERP_MODULES, UNUSED_SERVICE_FUNCTIONS, erp_tools
from agent.tools.web import web_tools
from backend import services


def all_modules():
    for info in pkgutil.walk_packages(agent.__path__, prefix="agent."):
        if ".tests" not in info.name and ".migrations" not in info.name:
            yield info.name


def declared_tools() -> tuple[Tool, ...]:
    return erp_tools() + web_tools() + memory_tools.TOOLS + skill_tools.TOOLS


class ModuleTests(SimpleTestCase):
    def test_every_module_imports(self):
        for name in all_modules():
            with self.subTest(module=name):
                importlib.import_module(name)

    def test_contract_stubs_document_every_public_callable(self):
        for name in all_modules():
            module = importlib.import_module(name)
            if "Contract stub" not in (module.__doc__ or ""):
                continue
            for attr, value in vars(module).items():
                if attr.startswith("_") or getattr(value, "__module__", None) != name:
                    continue
                if inspect.isfunction(value) or inspect.isclass(value):
                    with self.subTest(callable=f"{name}.{attr}"):
                        self.assertTrue(inspect.getdoc(value) or _is_data_class(value))


def _is_data_class(value):
    return inspect.isclass(value) and hasattr(value, "__dataclass_fields__")


class ToolSchemaTests(SimpleTestCase):
    def test_names_are_unique_and_match_the_pattern(self):
        names = [tool.name for tool in declared_tools()]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertRegex(name, TOOL_NAME_PATTERN)

    def test_every_input_schema_is_valid_json_schema_for_an_object(self):
        for tool in declared_tools():
            with self.subTest(tool=tool.name):
                Draft202012Validator.check_schema(tool.input_schema)
                self.assertEqual(tool.input_schema["type"], "object")
                self.assertFalse(tool.input_schema.get("additionalProperties", True))
                self.assertTrue(tool.description.strip())

    def test_schema_types_are_single_names(self):
        # Several providers reject ``"type": [..]`` lists in function schemas.
        def walk(schema, path):
            if isinstance(schema, dict):
                self.assertNotIsInstance(schema.get("type"), list, path)
                for key, value in schema.items():
                    walk(value, f"{path}.{key}")
            elif isinstance(schema, list):
                for index, value in enumerate(schema):
                    walk(value, f"{path}[{index}]")

        for tool in declared_tools():
            walk(tool.input_schema, tool.name)


class ErpCatalogueTests(SimpleTestCase):
    def test_forty_nine_erp_tools_from_ten_domains(self):
        tools = erp_tools()
        self.assertEqual(len(tools), 49)
        self.assertEqual(set(ERP_MODULES), set(services._DOMAINS))
        self.assertEqual({tool.source for tool in tools}, {"erp"})

    def test_every_exported_service_function_is_used_or_excluded(self):
        exported = {f"{domain}.{name}" for domain in services._DOMAINS
                    for name in getattr(services, domain).__all__}
        used = {name for tool in erp_tools() for name in tool.uses}
        self.assertEqual(used - exported, set(), "tools name functions that do not exist")
        self.assertEqual(exported - used - set(UNUSED_SERVICE_FUNCTIONS), set(),
                         "exported functions without a tool or an exclusion")
        self.assertEqual(used & set(UNUSED_SERVICE_FUNCTIONS), set(),
                         "excluded functions that a tool uses")
        self.assertTrue(all(reason.strip() for reason in UNUSED_SERVICE_FUNCTIONS.values()))

    def test_risks_follow_the_spec_catalogue(self):
        risks = {tool.name: tool.risk for tool in erp_tools()}
        destructive = {name for name, risk in risks.items() if risk == Risk.DESTRUCTIVE}
        self.assertEqual(destructive, {
            "tax_delete", "customer_delete", "customer_action_delete", "company_delete",
            "product_delete", "quote_delete", "sales_order_revert", "delivery_note_revert",
            "invoice_revert", "print_template_reset"})
        reads = {name for name, risk in risks.items() if risk == Risk.READ}
        self.assertTrue(all(name.endswith(("_list", "_get", "_search")) for name in reads))

    def test_other_toolsets(self):
        self.assertEqual({tool.name: (tool.source, tool.risk) for tool in web_tools()}, {
            "web_search": ("web", Risk.EXTERNAL), "web_fetch": ("web", Risk.EXTERNAL)})
        self.assertEqual([tool.name for tool in memory_tools.TOOLS],
                         ["memory_search", *memory_tools.WRITE_TOOL_NAMES])
        self.assertEqual([tool.name for tool in skill_tools.TOOLS],
                         ["skill_load", "skill_read_file"])
