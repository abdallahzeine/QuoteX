"""Real package acceptance, distinct from temporary registry unit fixtures."""
import re
from pathlib import Path
from django.test import SimpleTestCase
from agent.skills import registry
from agent.skills.parser import parse_skill_md
from agent.tools.erp import erp_tools
from agent.tools.registry import static_tools

PREFIXES = r'(?:quote|product|customer|company|tax|sales_order|delivery_note|invoice)'
# Fields the bodies name that are only in tool OUTPUT (quote_get / invoice_get payloads).
OUTPUT_FIELDS = {'tax_profile'}


def identifiers(body):
    """Every identifier that looks like a tool or field name: backticked words with an
    underscore (or a call), and any bare word_word token on an ERP prefix."""
    found = set(re.findall(r'`([a-z][a-z0-9_]*)(?:\(\))?`', body))
    found |= set(re.findall(rf'\b({PREFIXES}_[a-z_]+)\b', body))
    return {name for name in found if '_' in name}


def schema_fields():
    """Every property name in every tool input schema."""
    names = set()

    def walk(node):
        if isinstance(node, dict):
            names.update(node.get('properties', {}))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    for tool in static_tools():
        walk(tool.input_schema)
    return names


class BuiltinSkillAcceptanceTests(SimpleTestCase):
    def read(self, name):
        path = Path(registry.__file__).parent / 'builtin' / name / 'SKILL.md'
        self.assertTrue(path.is_file(), f'Required builtin absent: {path}')
        skill = parse_skill_md(path.read_text(encoding='utf-8'))
        self.assertEqual(skill.name, name)
        self.assertGreater(len(skill.description.split()), 4)
        self.assertGreater(len(skill.body.split()), 20)
        return skill.body

    def test_quote_to_cash_current_update_and_payment_contract(self):
        body = self.read('quote-to-cash')
        tools = {t.name: t for t in erp_tools()}
        # These names/fields are taken from the current full-replacement schema.
        self.assertIn('quote_get', body)
        self.assertIn('quote_update', body)
        self.assertRegex(body.lower(), r'(before|first|start|fetch|load|read|get)')
        for field in ('company_id', 'tax_id', 'cost_price'):
            self.assertIn(field, body)
        self.assertIn('null', body.lower())
        self.assertTrue({'company_id', 'tax_id', 'items'} <= set(tools['quote_update'].input_schema['required']))
        self.assertRegex(body.lower(), r'(all|every|full|replac|preserv|keep)')
        self.assertIn('invoice_set_payment', body)
        if 'invoice_revert' in body:
            self.assertRegex(body.lower(), r'paid')
            self.assertRegex(body.lower(), r'(delet|irrevers|permanent)')
        if 'sales_order_revert' in body or 'delivery_note_revert' in body:
            self.assertRegex(body.lower(), r'(cascad|linked|downstream|also.*delet)')

    def test_catalogue_maintenance_bulk_and_cleanup_contract(self):
        body = self.read('catalogue-maintenance')
        self.assertIn('product_bulk_create', body)
        self.assertIn('product_delete', body)
        self.assertRegex(body.lower(), r'(blocked|used|referenc|document)')
        self.assertRegex(body.lower(), r'(permanent|destruct|delet)')

    def test_referenced_tool_names_exist_in_current_catalogue(self):
        known = {t.name for t in static_tools()} | schema_fields() | OUTPUT_FIELDS
        for name in ('quote-to-cash', 'catalogue-maintenance'):
            body = self.read(name)
            candidates = identifiers(body)
            self.assertTrue(candidates & {t.name for t in erp_tools()},
                            f'{name}: no tool name recognised; the scan is broken')
            self.assertFalse(candidates - known, f'{name}: unknown identifiers {candidates - known}')

    def test_the_scan_catches_a_typo_and_a_missing_tool(self):
        known = {t.name for t in static_tools()} | schema_fields() | OUTPUT_FIELDS
        for text in ('Call `quote_updat` next.', 'then invoice_set_paymnt with paid=true',
                     'use product_serch', 'call `quote_get()` then `sales_order_make`'):
            with self.subTest(text=text):
                self.assertTrue(identifiers(text) - known)
        self.assertFalse(identifiers('Call `quote_get` then quote_update (customer_id, tax_id).') - known)
