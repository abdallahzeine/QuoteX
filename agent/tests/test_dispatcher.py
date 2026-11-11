"""dispatcher.resolve: how each tool call of a message is decided and recorded (SPEC 8.1,
8.5). Execution details (errors, taint, truncation, cancellation) are in
test_dispatcher_execution; gaps and approvals in test_dispatcher_gaps.

Real taxes tools run against the test database; the catalogue is built from them.
"""

from django.test import TestCase

from agent.models import ToolCall
from agent.models.choices import DecisionSource, RunStatus, ToolCallStatus
from agent.llm.types import ToolResultBlock, ToolUseBlock
from agent.prompts.system import TOOL_OUTPUT_NOTICE
from agent.runtime import dispatcher
from agent.runtime.dispatcher import (DECLINED, INVALID_ARGUMENTS, POLICY_DENIED,
                                      ApprovalDecision, Outcome, PendingToolUses)
from agent.runtime.events import EventWriter
from agent.tests.support import (assistant_calls, call_tool, event_rows, last_message,
                                 make_conversation, make_run, tax_catalogue)
from backend.services import taxes


class ResolveCase(TestCase):
    mode = "auto"

    def setUp(self):
        self.conversation = make_conversation(permission_mode=self.mode)
        self.run_row = make_run(self.conversation, status=RunStatus.RUNNING)

    def resolve(self, *blocks, catalogue=None, run=None):
        message = assistant_calls(self.conversation, *blocks)
        pending = PendingToolUses(message.seq, tuple(blocks))
        self.message_seq = message.seq
        run = run or self.run_row
        return dispatcher.resolve(run, pending, catalogue=catalogue or tax_catalogue(),
                                  events=EventWriter(run.id))

    def rows(self):
        return list(ToolCall.objects.filter(run=self.run_row).order_by("id"))

    def results(self) -> tuple[ToolResultBlock, ...]:
        row, blocks = last_message(self.conversation)
        self.assertEqual(row.role, "user")
        self.assertTrue(all(isinstance(block, ToolResultBlock) for block in blocks))
        return blocks


class AllowedCallTests(ResolveCase):
    def test_a_read_runs_and_is_recorded(self):
        taxes.create_tax({"name": "VAT", "rate": "0.15"})
        expected = call_tool("tax_list", {"search": "VAT"})
        outcome = self.resolve(ToolUseBlock("call_1", "tax_list", {"search": "VAT"}))
        self.assertEqual(outcome, Outcome.DONE)
        [row] = self.rows()
        self.assertEqual(
            (row.message_seq, row.tool_use_id, row.name, row.source, row.risk, row.arguments,
             row.status, row.decided_by),
            (self.message_seq, "call_1", "tax_list", "erp", "read", {"search": "VAT"},
             ToolCallStatus.SUCCEEDED, DecisionSource.MODE))
        self.assertEqual(row.result, expected.content)
        self.assertEqual(row.result_summary, expected.summary)
        self.assertEqual(row.refs, [ref.to_json() for ref in expected.refs])
        self.assertEqual(row.error, "")
        self.assertIsNotNone(row.started_at)
        self.assertIsNotNone(row.finished_at)
        [block] = self.results()
        self.assertEqual(block, dispatcher.result_block(row))
        self.assertEqual((block.tool_use_id, block.is_error), ("call_1", False))
        self.assertTrue(block.content.startswith(TOOL_OUTPUT_NOTICE + "\n<tool_output>"))
        self.assertIn('"name": "VAT"', block.content)

    def test_start_and_end_events_carry_the_row_id(self):
        self.resolve(ToolUseBlock("call_1", "tax_create", {"name": "VAT", "rate": "0.15"}))
        [row] = self.rows()
        self.assertEqual(event_rows(self.run_row, "tool.start", "tool.end"), [
            ("tool.start", {"tool_call_id": row.id, "name": "tax_create", "source": "erp",
                            "risk": "write", "arguments": {"name": "VAT", "rate": "0.15"},
                            "v": 1}),
            ("tool.end", {"tool_call_id": row.id, "status": "succeeded",
                          "summary": 'Created tax profile "VAT" (15%).', "refs": row.refs,
                          "is_error": False, "v": 1}),
        ])
        self.assertEqual(row.refs, [{"kind": "tax", "id": row.result["id"], "label": "VAT",
                                     "url": "/taxes/"}])

    def test_several_calls_run_one_at_a_time_in_block_order(self):
        outcome = self.resolve(
            ToolUseBlock("a", "tax_create", {"name": "First", "rate": "0.1"}),
            ToolUseBlock("b", "tax_create", {"name": "Second", "rate": "0.2"}),
            ToolUseBlock("c", "tax_list", {}))
        self.assertEqual(outcome, Outcome.DONE)
        rows = self.rows()
        self.assertEqual([(r.tool_use_id, r.status) for r in rows],
                         [("a", "succeeded"), ("b", "succeeded"), ("c", "succeeded")])
        self.assertEqual(rows[2].result["count"], 2)  # the list ran after both creates
        self.assertEqual([block.tool_use_id for block in self.results()], ["a", "b", "c"])
        self.assertEqual(self.conversation.messages.count(), 2)  # one results message
        starts = [p["tool_call_id"] for _, p in event_rows(self.run_row, "tool.start")]
        self.assertEqual(starts, [row.id for row in rows])

    def test_a_grant_allows_a_destructive_call(self):
        tax = taxes.create_tax({"name": "Old", "rate": "0.1"})
        self.conversation.grants = ["tax_delete"]
        self.conversation.save()
        self.resolve(ToolUseBlock("d", "tax_delete", {"tax_id": tax.id}))
        [row] = self.rows()
        self.assertEqual((row.status, row.decided_by), ("succeeded", DecisionSource.GRANT))


class ApprovalTests(ResolveCase):
    mode = "ask"

    def test_a_call_that_asks_pauses_the_whole_message(self):
        outcome = self.resolve(ToolUseBlock("r", "tax_list", {}),
                               ToolUseBlock("w", "tax_create", {"name": "VAT", "rate": "0.15"}))
        self.assertEqual(outcome, Outcome.NEEDS_APPROVAL)
        read, write = self.rows()
        self.assertEqual((read.status, read.decided_by), ("approved", DecisionSource.MODE))
        self.assertEqual((write.status, write.decided_by),
                         ("pending_approval", DecisionSource.MODE))
        self.assertTrue(write.decision_reason.strip())
        self.assertEqual(self.conversation.messages.count(), 1)  # no results yet
        self.assertFalse(taxes.list_taxes().items)
        self.assertEqual(event_rows(self.run_row, "tool.start", "tool.end",
                                    "tool.approval_required"), [
            ("tool.approval_required", {"tool_call_id": write.id, "name": "tax_create",
                                        "risk": "write",
                                        "arguments": {"name": "VAT", "rate": "0.15"},
                                        "reason": write.decision_reason, "v": 1}),
        ])

    def test_after_the_decisions_the_same_calls_run_without_new_rows(self):
        blocks = (ToolUseBlock("r", "tax_list", {}),
                  ToolUseBlock("w", "tax_create", {"name": "VAT", "rate": "0.15"}),
                  ToolUseBlock("x", "tax_create", {"name": "Nope", "rate": "0.2"}))
        self.resolve(*blocks)
        _, write, refused = self.rows()
        dispatcher.apply_decisions(self.run_row, [
            ApprovalDecision(write.id, approve=True),
            ApprovalDecision(refused.id, approve=False, reason="Wrong rate")])
        pending = PendingToolUses(self.message_seq, blocks)
        outcome = dispatcher.resolve(self.run_row, pending, catalogue=tax_catalogue(),
                                     events=EventWriter(self.run_row.id))
        self.assertEqual(outcome, Outcome.DONE)
        self.assertEqual([(r.tool_use_id, r.status) for r in self.rows()],
                         [("r", "succeeded"), ("w", "succeeded"), ("x", "denied")])
        self.assertEqual([t.name for t in taxes.list_taxes().items], ["VAT"])
        first, second, third = self.results()
        self.assertFalse(first.is_error or second.is_error)
        self.assertTrue(third.is_error)
        self.assertIn(DECLINED.format(reason="Wrong rate"), third.content)

    def test_a_policy_ask_asks_even_for_a_read(self):
        outcome = self.resolve(ToolUseBlock("r", "tax_list", {}),
                               catalogue=tax_catalogue(policies={"tax_list": "ask"}))
        self.assertEqual(outcome, Outcome.NEEDS_APPROVAL)
        [row] = self.rows()
        self.assertEqual((row.status, row.decided_by),
                         ("pending_approval", DecisionSource.POLICY))

    def test_taint_asks_even_with_a_grant(self):
        tax = taxes.create_tax({"name": "Old", "rate": "0.1"})
        self.conversation.permission_mode = "full_auto"
        self.conversation.grants = ["tax_delete"]
        self.conversation.save()
        self.run_row.tainted = True
        self.run_row.save()
        outcome = self.resolve(ToolUseBlock("d", "tax_delete", {"tax_id": tax.id}))
        self.assertEqual(outcome, Outcome.NEEDS_APPROVAL)
        [row] = self.rows()
        self.assertEqual((row.status, row.decided_by),
                         ("pending_approval", DecisionSource.TAINT))


class RefusedCallTests(ResolveCase):
    def test_a_policy_denied_tool_is_recorded_as_denied_without_validation(self):
        catalogue = tax_catalogue(denied=["tax_delete"])
        outcome = self.resolve(ToolUseBlock("d", "tax_delete", {"tax_id": "not a number"}),
                               catalogue=catalogue)
        self.assertEqual(outcome, Outcome.DONE)
        [row] = self.rows()
        self.assertEqual((row.status, row.decided_by, row.decision_reason, row.source,
                          row.risk),
                         ("denied", DecisionSource.POLICY, "Tool policy: deny", "erp",
                          "destructive"))
        [block] = self.results()
        self.assertTrue(block.is_error)
        self.assertIn(POLICY_DENIED, block.content)
        self.assertEqual(block, dispatcher.result_block(row))

    def test_an_unknown_tool_fails_validation(self):
        outcome = self.resolve(ToolUseBlock("u", "tax_explode", {"now": True}),
                               ToolUseBlock("l", "tax_list", {}))
        self.assertEqual(outcome, Outcome.DONE)
        unknown, listed = self.rows()
        self.assertEqual((unknown.status, unknown.decided_by, unknown.source, unknown.risk),
                         ("failed", DecisionSource.VALIDATION, "", ""))
        self.assertEqual(listed.status, "succeeded")
        first, second = self.results()
        self.assertTrue(first.is_error)
        self.assertIn("tax_explode", first.content)
        self.assertFalse(second.is_error)

    def test_arguments_that_break_the_schema_fail_validation(self):
        self.resolve(ToolUseBlock("p", "tax_list", {"page": 0}),
                     ToolUseBlock("c", "tax_create", {"name": "No rate"}))
        page, create = self.rows()
        for row in (page, create):
            self.assertEqual((row.status, row.decided_by),
                             ("failed", DecisionSource.VALIDATION))
        self.assertEqual(page.arguments, {"page": 0})
        self.assertFalse(taxes.list_taxes().items)
        self.assertTrue(all(block.is_error for block in self.results()))
        self.assertIn("rate", self.results()[1].content)

    def test_arguments_that_are_not_json_are_quoted_back(self):
        raw = '{"search": "VAT", "page": 1'
        self.resolve(ToolUseBlock("j", "tax_list", {}, invalid_arguments=raw))
        [row] = self.rows()
        self.assertEqual((row.status, row.decided_by), ("failed", DecisionSource.VALIDATION))
        [block] = self.results()
        self.assertTrue(block.is_error)
        self.assertIn(INVALID_ARGUMENTS.format(raw=raw), block.content)

    def test_quoted_raw_arguments_are_cut_to_500_characters(self):
        raw = "x" * 600
        self.resolve(ToolUseBlock("j", "tax_list", {}, invalid_arguments=raw))
        [block] = self.results()
        self.assertIn(INVALID_ARGUMENTS.format(raw="x" * 500), block.content)
        self.assertNotIn("x" * 501, block.content)
