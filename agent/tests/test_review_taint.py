"""Approval must account for taint acquired earlier in the same batch."""

from unittest.mock import patch

from django.test import TestCase

from agent.models import ToolCall
from agent.runtime.dispatcher import ApprovalDecision, apply_decisions
from agent.tests.support import LoopTestCase, event_rows, make_tool, tax_catalogue
from agent.tools.base import Risk, ToolResult


class BatchTaintTests(LoopTestCase, TestCase):
    mode = 'full_auto'

    def check_batch(self, *, memory=False, result_taint=False):
        executed = []
        read = make_tool('outside', lambda ctx, args: ToolResult('external', tainted=True),
                         risk=Risk.READ if result_taint else Risk.EXTERNAL)
        write = make_tool('change', lambda ctx, args: executed.append(ctx.tool_call_id)
                          or ToolResult('changed'), risk=Risk.WRITE if memory else Risk.DESTRUCTIVE,
                          source='memory' if memory else 'erp')
        self.fake.calls(('outside', {}), ('change', {})).reply('Done.')
        with patch('agent.runtime.loop.build_catalogue', return_value=tax_catalogue(read, write)):
            self.assertEqual(self.advance(), 'awaiting_approval')
            first, second = ToolCall.objects.filter(run=self.run_row).order_by('id')
            self.assertEqual((first.status, first.result), ('succeeded', 'external'))
            self.assertEqual((second.status, second.decided_by), ('pending_approval', 'taint'))
            self.assertEqual(executed, [])
            self.assertEqual(event_rows(self.run_row, 'tool.approval_required')[0][1]['tool_call_id'], second.id)
            self.assertEqual(self.conversation.messages.last().role, 'assistant')
            apply_decisions(self.reload(), [ApprovalDecision(second.id, True)])
            self.assertEqual(self.advance(), 'completed')
        self.assertEqual(executed, [second.id])
        first.refresh_from_db()
        self.assertEqual(first.result, 'external')
        self.assertEqual(len(event_rows(self.run_row, 'tool.start')), 2)
        self.fake.assert_exhausted()

    def test_external_read_then_destructive_call_pauses(self):
        self.check_batch()

    def test_external_read_then_memory_write_pauses(self):
        self.check_batch(memory=True)

    def test_result_taint_also_pauses_later_call(self):
        self.check_batch(result_taint=True)
