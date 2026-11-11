"""Real package acceptance, distinct from temporary registry unit fixtures."""
import re
from pathlib import Path
from django.test import SimpleTestCase
from agent.skills import registry
from agent.skills.parser import parse_skill_md
from agent.tools.erp import erp_tools
from agent.tools.registry import static_tools

PREFIXES = r'(?:quote|product|customer|company|tax|sales_order|delivery_note|invoice)'
# Names the bodies use that are only in tool OUTPUT (quote_get payload, page envelope).
OUTPUT_FIELDS = {'tax_profile', 'has_next'}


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


class BuiltinSpecificityTests(SimpleTestCase):
    """The bodies are read by a small model: short numbered steps, exact field mappings."""

    def body(self, name):
        return BuiltinSkillAcceptanceTests.read(self, name)

    def lines(self, name):
        return self.body(name).splitlines()

    def test_both_bodies_are_numbered_steps_with_short_lines(self):
        for name, steps in (('quote-to-cash', 25), ('catalogue-maintenance', 15)):
            with self.subTest(name=name):
                lines = self.lines(name)
                numbered = [line for line in lines if re.match(r'\s*\d+\. ', line)]
                self.assertGreaterEqual(len(numbered), steps)
                self.assertLess(max(map(len, lines)), 260, 'a line is a paragraph, not a step')
                prose = [line for line in lines if line and not line.startswith(('#', ' ', '-'))
                         and not re.match(r'\d+\. ', line)]
                self.assertLessEqual(len(prose), 3, prose)

    def test_quote_to_cash_says_where_unit_price_comes_from(self):
        line = next(line for line in self.lines('quote-to-cash') if 'selling_price' in line)
        self.assertIn('unit_price', line)
        self.assertRegex(line, r'(?i)unless the user')

    def test_quote_to_cash_maps_quote_get_output_to_quote_update_input(self):
        lines = self.lines('quote-to-cash')
        for output, field in (('customer.id', 'customer_id'), ('company.id', 'company_id'),
                              ('tax_profile.id', 'tax_id'), ('product.id', 'product_id')):
            with self.subTest(field=field):
                self.assertTrue(any(output in line and field in line for line in lines),
                                f'no line maps {output} to {field}')
        for absent in ('company', 'tax_profile'):
            self.assertTrue(any(absent in line and 'null' in line for line in lines), absent)
        item = next(line for line in lines if 'product.id' in line)
        for field in ('quantity', 'unit_price', 'cost_price'):
            self.assertIn(field, item)

    def test_quote_to_cash_keeps_company_and_tax_unless_asked_to_change(self):
        line = next(line for line in self.lines('quote-to-cash')
                    if 'company_id' in line and 'tax_id' in line and 'unless' in line)
        self.assertRegex(line, r'(?i)current')
        self.assertRegex(line, r'(?i)unless the user asks')

    def test_quote_to_cash_says_payment_sets_the_paid_date_to_now(self):
        line = next(line for line in self.lines('quote-to-cash')
                    if 'invoice_set_payment' in line and 'paid' in line)
        self.assertRegex(line, r'(?i)paid date to now')

    def test_quote_to_cash_create_sets_company_and_tax_only_when_the_user_names_them(self):
        line = next(line for line in self.lines('quote-to-cash')
                    if line.lstrip().startswith(tuple('0123456789')) and 'tax_id' in line
                    and 'quote_update' not in line and 'Keep' not in line)
        self.assertIn('company_id', line)
        self.assertRegex(line, r'(?i)only when')

    def test_catalogue_maintenance_keeps_its_bulk_and_delete_rules(self):
        text = self.body('catalogue-maintenance').lower()
        for needle in ('all or nothing', '0-based', 'at most 100', 'selling_price` must be at least',
                       'explicitly selected', 'three counts', 'blocked'):
            self.assertIn(needle, text)
