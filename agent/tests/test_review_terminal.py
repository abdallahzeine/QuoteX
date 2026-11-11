"""Every finished audited call has a terminal event, even without a start."""

from django.test import TestCase

from agent.llm.types import ToolUseBlock
from agent.models import ToolCall
from agent.runtime import dispatcher
from agent.runtime.dispatcher import ApprovalDecision
from agent.runtime.events import EventWriter
from agent.tests.support import (assistant_calls, event_rows, make_conversation,
                                 make_run, tax_catalogue)


class TerminalCallTests(TestCase):
    def setUp(self):
        self.conversation = make_conversation(permission_mode='ask')
        self.run = make_run(self.conversation, status='running')

    def resolve(self, block, **catalogue):
        assistant_calls(self.conversation, block)
        return dispatcher.resolve(self.run, dispatcher.pending_tool_uses(self.conversation),
                                  catalogue=tax_catalogue(**catalogue), events=EventWriter(self.run.id))

    def assert_terminal(self):
        row = ToolCall.objects.get(run=self.run)
        ends = event_rows(self.run, 'tool.end')
        self.assertEqual(len(ends), 1)
        self.assertEqual(ends[0][1], {'tool_call_id': row.id, 'status': row.status,
                         'summary': row.result_summary or row.error or row.decision_reason,
                         'refs': [], 'is_error': True, 'v': 1})
        self.assertIsNotNone(row.finished_at)
        self.assertEqual(event_rows(self.run, 'tool.start'), [])

    def test_policy_denial_emits_end(self):
        self.resolve(ToolUseBlock('x', 'tax_delete', {}), denied=['tax_delete'])
        self.assert_terminal()

    def test_permission_denial_emits_end(self):
        # memory mode off is a permission denial for a tool still in the catalogue.
        from agent.tools.base import Risk, ToolResult
        from agent.tests.support import make_tool
        from agent.tools.registry import Catalogue
        tool = make_tool('memory_write', lambda ctx, args: ToolResult('unused'),
                         source='memory', risk=Risk.WRITE)
        assistant_calls(self.conversation, ToolUseBlock('x', tool.name, {}))
        dispatcher.resolve(self.run, dispatcher.pending_tool_uses(self.conversation),
                           catalogue=Catalogue(tools=(tool,), memory_write_mode='off'),
                           events=EventWriter(self.run.id))
        self.assert_terminal()

    def test_unknown_tool_emits_end(self):
        self.resolve(ToolUseBlock('x', 'unknown', {}))
        self.assert_terminal()

    def test_schema_error_emits_end(self):
        self.resolve(ToolUseBlock('x', 'tax_list', {'page': 0}))
        self.assert_terminal()

    def test_invalid_json_emits_end(self):
        self.resolve(ToolUseBlock('x', 'tax_list', {}, invalid_arguments='{bad'))
        self.assert_terminal()

    def test_user_denial_emits_end_immediately_and_only_once(self):
        self.resolve(ToolUseBlock('x', 'tax_create', {'name': 'VAT', 'rate': '.15'}))
        row = ToolCall.objects.get(run=self.run)
        dispatcher.apply_decisions(self.run, [ApprovalDecision(row.id, False, reason='Keep it')])
        self.assert_terminal()
        dispatcher.resolve(self.run, dispatcher.pending_tool_uses(self.conversation),
                           catalogue=tax_catalogue(), events=EventWriter(self.run.id))
        self.assert_terminal()

    def test_gap_repair_emits_end_for_a_call_that_never_started(self):
        assistant_calls(self.conversation, ToolUseBlock('x', 'tax_list', {}))
        dispatcher.close_gaps(self.conversation)
        self.assert_terminal()
        self.assertEqual(dispatcher.close_gaps(self.conversation), 0)
        self.assert_terminal()
