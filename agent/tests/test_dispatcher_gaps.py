"""Open tool uses, rebuilt answers and approval decisions (SPEC 7.6, 8.5):
pending_tool_uses, result_block, close_gaps and apply_decisions."""

from django.test import TestCase

from agent.llm.types import TextBlock, ToolResultBlock, ToolUseBlock
from agent.models import AgentSettings, RunEvent, ToolCall
from agent.models.choices import DecisionSource, RunStatus
from agent.runtime import dispatcher
from agent.runtime.dispatcher import (DECLINED, NOT_EXECUTED, OUTCOME_UNKNOWN, POLICY_DENIED,
                                      ApprovalDecision, PendingToolUses)
from agent.tools.base import ToolResult
from agent.tests.support import (add_message, assistant_calls, last_message,
                                 make_conversation, make_run)

BIG = 1_000_000


def tool_call(run, message_seq, tool_use_id, status, **fields):
    fields.setdefault("name", "tax_create")
    fields.setdefault("source", "erp")
    fields.setdefault("risk", "write")
    return ToolCall.objects.create(run=run, message_seq=message_seq, tool_use_id=tool_use_id,
                                   status=status, **fields)


class PendingToolUsesTests(TestCase):
    def test_none_without_an_open_assistant_message(self):
        conversation = make_conversation()
        self.assertIsNone(dispatcher.pending_tool_uses(conversation))
        add_message(conversation, "user", "Hi")
        self.assertIsNone(dispatcher.pending_tool_uses(conversation))
        add_message(conversation, "assistant", "Hello.")
        self.assertIsNone(dispatcher.pending_tool_uses(conversation))

    def test_the_tool_uses_of_the_last_assistant_message(self):
        conversation = make_conversation()
        add_message(conversation, "user", "Two taxes please.")
        first = ToolUseBlock("a", "tax_create", {"name": "A", "rate": "0.1"})
        second = ToolUseBlock("b", "tax_list", {})
        message = assistant_calls(conversation, first, second, text="Creating.")
        self.assertEqual(dispatcher.pending_tool_uses(conversation),
                         PendingToolUses(message.seq, (first, second)))
        add_message(conversation, "user", [ToolResultBlock("a", "ok"),
                                           ToolResultBlock("b", "ok")])
        self.assertIsNone(dispatcher.pending_tool_uses(conversation))


class ResultBlockTests(TestCase):
    def setUp(self):
        self.run_row = make_run()

    def test_finished_calls_rebuild_what_the_model_received(self):
        ok = tool_call(self.run_row, 2, "a", "succeeded", result={"id": 3, "name": "VAT"})
        self.assertEqual(dispatcher.result_block(ok),
                         dispatcher.format_result("a", ToolResult({"id": 3, "name": "VAT"}),
                                                  limit=BIG))
        failed = tool_call(self.run_row, 2, "b", "failed", result={"error": "Bad rate."})
        block = dispatcher.result_block(failed)
        self.assertEqual(block, dispatcher.format_result(
            "b", ToolResult({"error": "Bad rate."}, is_error=True), limit=BIG))
        self.assertTrue(block.is_error)

    def test_a_stored_result_is_not_cut_again(self):
        settings = AgentSettings.load()
        settings.limits = {"max_tool_result_chars": 100}
        settings.save()
        row = tool_call(self.run_row, 2, "a", "succeeded", result="z" * 300)
        self.assertIn("z" * 300, dispatcher.result_block(row).content)

    def test_denied_calls(self):
        policy = tool_call(self.run_row, 2, "a", "denied", decided_by=DecisionSource.POLICY,
                           decision_reason="Tool policy: deny")
        user = tool_call(self.run_row, 2, "b", "denied", decided_by=DecisionSource.USER,
                         decision_reason="Too risky")
        silent = tool_call(self.run_row, 2, "c", "denied", decided_by=DecisionSource.USER)
        for row, text in ((policy, POLICY_DENIED), (user, DECLINED.format(reason="Too risky")),
                          (silent, "no reason given")):
            with self.subTest(row.tool_use_id):
                block = dispatcher.result_block(row)
                self.assertEqual(block.tool_use_id, row.tool_use_id)
                self.assertTrue(block.is_error)
                self.assertIn(text, block.content)

    def test_calls_without_an_outcome_have_no_block(self):
        for status in ("pending_approval", "approved", "running"):
            with self.subTest(status):
                with self.assertRaises(ValueError):
                    dispatcher.result_block(tool_call(self.run_row, 2, status, status))


class CloseGapsTests(TestCase):
    def test_no_gap_adds_nothing(self):
        conversation = make_conversation()
        self.assertEqual(dispatcher.close_gaps(conversation), 0)
        add_message(conversation, "user", "Hi")
        add_message(conversation, "assistant", "Hello.")
        self.assertEqual(dispatcher.close_gaps(conversation), 0)
        self.assertEqual(conversation.messages.count(), 2)

    def test_answers_every_open_use_keeping_real_outcomes(self):
        conversation = make_conversation()
        earlier = make_run(conversation, status=RunStatus.INTERRUPTED)
        add_message(conversation, "user", "Do things.")
        # An earlier message reused the id "a"; its row must not be taken for the new one.
        old = assistant_calls(conversation, ToolUseBlock("a", "tax_list", {}))
        tool_call(earlier, old.seq, "a", "failed", result={"error": "old"})
        add_message(conversation, "user", [ToolResultBlock("a", "old", True)])
        ids = ["a", "b", "c", "d", "e", "f", "g"]
        message = assistant_calls(conversation, *(ToolUseBlock(i, "tax_create", {}) for i in ids))
        seq = message.seq
        rows = {
            "a": tool_call(earlier, seq, "a", "succeeded", result={"id": 1}),
            "b": tool_call(earlier, seq, "b", "failed", result={"error": "Bad rate."}),
            "c": tool_call(earlier, seq, "c", "denied", decided_by=DecisionSource.USER,
                           decision_reason="No"),
            "d": tool_call(earlier, seq, "d", "running"),
            "e": tool_call(earlier, seq, "e", "pending_approval"),
            "f": tool_call(earlier, seq, "f", "approved"),
        }
        kept = {key: dispatcher.result_block(rows[key]) for key in "abc"}

        self.assertEqual(dispatcher.close_gaps(conversation), 7)

        row, blocks = last_message(conversation)
        self.assertEqual((row.role, row.seq), ("user", seq + 1))
        self.assertEqual([block.tool_use_id for block in blocks], ids)
        self.assertEqual(list(blocks[:3]), [kept["a"], kept["b"], kept["c"]])
        for key in "abc":
            before, after = rows[key], ToolCall.objects.get(pk=rows[key].pk)
            self.assertEqual((after.status, after.result), (before.status, before.result))
        unknown = ToolCall.objects.get(pk=rows["d"].pk)
        self.assertEqual(unknown.status, "failed")
        self.assertIn(OUTCOME_UNKNOWN, unknown.error)
        self.assertIsNotNone(unknown.finished_at)
        self.assertTrue(blocks[3].is_error)
        self.assertIn(OUTCOME_UNKNOWN, blocks[3].content)
        for key, block in zip("efg", blocks[4:]):
            with self.subTest(key):
                self.assertTrue(block.is_error)
                self.assertIn(NOT_EXECUTED, block.content)
        for key in "ef":
            self.assertEqual(ToolCall.objects.get(pk=rows[key].pk).status, "failed")
        self.assertEqual(ToolCall.objects.get(tool_use_id="g").status, 'failed')
        self.assertEqual(list(RunEvent.objects.values_list('type', flat=True)), ['tool.end'] * 4)
        self.assertEqual(dispatcher.close_gaps(conversation), 0)

    def test_a_message_with_text_and_tool_uses_gets_results_only_for_the_uses(self):
        conversation = make_conversation()
        add_message(conversation, "user", "Go.")
        add_message(conversation, "assistant", [TextBlock("Working."),
                                                ToolUseBlock("x", "tax_list", {})])
        self.assertEqual(dispatcher.close_gaps(conversation), 1)
        _, blocks = last_message(conversation)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].tool_use_id, "x")


class ApplyDecisionsTests(TestCase):
    def setUp(self):
        self.conversation = make_conversation(grants=["tax_list"])
        self.run_row = make_run(self.conversation, status=RunStatus.AWAITING_APPROVAL)
        self.create = tool_call(self.run_row, 2, "a", "pending_approval", name="tax_create")
        self.delete = tool_call(self.run_row, 2, "b", "pending_approval", name="tax_delete",
                                risk="destructive")

    def test_records_each_decision(self):
        done = dispatcher.apply_decisions(self.run_row, [
            ApprovalDecision(self.create.id, approve=True),
            ApprovalDecision(self.delete.id, approve=False, reason="Keep it")])
        self.assertTrue(done)
        self.create.refresh_from_db()
        self.delete.refresh_from_db()
        self.assertEqual((self.create.status, self.create.decided_by),
                         ("approved", DecisionSource.USER))
        self.assertEqual((self.delete.status, self.delete.decided_by,
                          self.delete.decision_reason),
                         ("denied", DecisionSource.USER, "Keep it"))
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.grants, ["tax_list"])

    def test_some_still_pending(self):
        done = dispatcher.apply_decisions(self.run_row,
                                          [ApprovalDecision(self.create.id, approve=True)])
        self.assertFalse(done)
        self.delete.refresh_from_db()
        self.assertEqual(self.delete.status, "pending_approval")

    def test_remember_grants_the_tool_in_this_conversation(self):
        dispatcher.apply_decisions(self.run_row, [
            ApprovalDecision(self.create.id, approve=True, remember=True)])
        self.conversation.refresh_from_db()
        self.assertEqual(sorted(self.conversation.grants), ["tax_create", "tax_list"])
        other = tool_call(self.run_row, 3, "c", "pending_approval", name="tax_create")
        dispatcher.apply_decisions(self.run_row, [
            ApprovalDecision(other.id, approve=True, remember=True)])
        self.conversation.refresh_from_db()
        self.assertEqual(sorted(self.conversation.grants), ["tax_create", "tax_list"])

    def test_an_id_that_is_not_a_pending_call_of_the_run_is_refused(self):
        stranger = tool_call(make_run(), 2, "z", "pending_approval")
        finished = tool_call(self.run_row, 3, "d", "succeeded")
        for tool_call_id in (stranger.id, finished.id, 99_999):
            with self.subTest(tool_call_id):
                with self.assertRaises(ValueError):
                    dispatcher.apply_decisions(
                        self.run_row, [ApprovalDecision(tool_call_id, approve=True)])
        stranger.refresh_from_db()
        self.assertEqual(stranger.status, "pending_approval")
