"""loop.advance with a scripted FakeProvider: answers, tool calls, approvals, denials and
stop reasons (SPEC 7.1, 7.2, 8.5). Cancellation, limits, claims, resume, repair and
failures are in test_loop_control.

The registry, dispatcher, context, model step and taxes tools are real; compaction
(phase 8) and the later-phase prompt parts are stand-ins (``LoopTestCase``).
"""

from django.test import TestCase

from agent.llm.types import (Completed, Message, StopReason, TextBlock, ToolResultBlock,
                             ToolUseBlock)
from agent.models import ToolCall, ToolPolicy
from agent.models.choices import DecisionSource
from agent.prompts.system import BASE_INSTRUCTIONS
from agent.runtime import dispatcher
from agent.runtime.dispatcher import (DECLINED, INVALID_ARGUMENTS, POLICY_DENIED,
                                      ApprovalDecision)
from agent.runtime.loop import MAX_TOKENS_MESSAGE, REFUSED_MESSAGE
from agent.tests.support import (DEFAULT_USAGE, FAKE_MODEL, LoopTestCase,
                                 collapsed_event_types, event_rows, run_statuses)
from backend.services import taxes


def last_blocks(request):
    return request.messages[-1].content


class AnswerTests(LoopTestCase, TestCase):
    def test_plain_answer(self):
        self.fake.reply("All done.")
        self.assertEqual(self.advance(), "completed")
        run = self.assert_finished("completed")
        self.assertEqual(run.steps, 1)
        self.assertIsNotNone(run.started_at)
        self.assertIsNotNone(run.finished_at)
        self.assertIsNone(run.active_since)
        self.assertGreaterEqual(run.active_seconds, 0)
        self.assertEqual(run.usage, DEFAULT_USAGE.to_json())
        messages = list(self.conversation.messages.order_by("seq"))
        self.assertEqual([(m.seq, m.role) for m in messages], [(1, "user"), (2, "assistant")])
        self.assertEqual(run_statuses(run), ["running", "completed"])
        self.assertEqual(collapsed_event_types(run), [
            "run.status", "message.start", "text.delta", "message.end", "run.status"])
        [request] = self.fake.requests
        self.assertEqual(request.model, FAKE_MODEL)
        self.assertEqual(list(request.messages), [Message("user", [TextBlock("Do it.")])])
        self.assertEqual(request.system[0].text, BASE_INSTRUCTIONS)
        names = [spec.name for spec in request.tools]
        self.assertIn("tax_list", names)
        self.assertNotIn("web_search", names)  # no search backend in the stand-ins
        self.assertEqual(self.fake.configs[-1].timeout_s, 120)

    def test_compaction_runs_before_each_model_call(self):
        self.fake.call("tax_list", {}).reply("Nothing yet.")
        self.advance()
        self.assert_finished("completed")
        self.assertEqual(self.compaction.points, [(0, False), (1, False)])
        self.assertEqual({call["context_window"] for call in self.compaction.calls}, {32_000})
        self.assertEqual({call["run_id"] for call in self.compaction.calls}, {self.run_row.id})

    def test_tool_call_then_answer(self):
        taxes.create_tax({"name": "VAT", "rate": "0.15"})
        self.fake.call("tax_list", {"search": "VAT"}, id="c1").reply("VAT is 15%.")
        self.assertEqual(self.advance(), "completed")
        run = self.assert_finished("completed")
        self.assertEqual(run.steps, 2)
        [row] = ToolCall.objects.filter(run=run)
        self.assertEqual((row.name, row.status, row.decided_by, row.message_seq),
                         ("tax_list", "succeeded", DecisionSource.MODE, 2))
        second = self.fake.requests[1]
        self.assertEqual([m.role for m in second.messages], ["user", "assistant", "user"])
        self.assertEqual(second.messages[1].content,
                         (ToolUseBlock("c1", "tax_list", {"search": "VAT"}),))
        [result] = last_blocks(second)
        self.assertEqual(result, dispatcher.result_block(row))
        self.assertFalse(result.is_error)
        self.assertEqual(collapsed_event_types(run), [
            "run.status", "message.start", "message.end", "tool.start", "tool.end",
            "message.start", "text.delta", "message.end", "run.status"])

    def test_several_tool_calls_in_one_message(self):
        self.fake.calls(("tax_create", {"name": "VAT", "rate": "0.15"}, "a"),
                        ("tax_create", {"name": "Zero", "rate": "0"}, "b"),
                        text="Creating both.")
        self.fake.reply("Created VAT and Zero.")
        self.advance()
        run = self.assert_finished("completed")
        self.assertEqual(sorted(t.name for t in taxes.list_taxes().items), ["VAT", "Zero"])
        rows = list(ToolCall.objects.filter(run=run).order_by("id"))
        self.assertEqual([(r.tool_use_id, r.status) for r in rows],
                         [("a", "succeeded"), ("b", "succeeded")])
        blocks = last_blocks(self.fake.requests[1])
        self.assertEqual([b.tool_use_id for b in blocks], ["a", "b"])
        self.assertTrue(all(isinstance(b, ToolResultBlock) and not b.is_error for b in blocks))
        self.assertEqual(self.conversation.messages.count(), 4)


class ApprovalTests(LoopTestCase, TestCase):
    mode = "ask"

    def pause_on_create(self):
        self.fake.call("tax_create", {"name": "VAT", "rate": "0.15"}, id="w")
        self.assertEqual(self.advance(), "awaiting_approval")
        run = self.assert_finished("awaiting_approval")
        self.assertIsNone(run.active_since)
        self.assertIsNone(run.finished_at)
        self.assertEqual(run_statuses(run), ["running", "awaiting_approval"])
        self.assertEqual(taxes.list_taxes().items, ())
        [row] = ToolCall.objects.filter(run=run)
        self.assertEqual(row.status, "pending_approval")
        self.assertEqual(len(event_rows(run, "tool.approval_required")), 1)
        return run, row

    def test_approval_then_continue(self):
        run, row = self.pause_on_create()
        started_at = run.started_at
        type(run).objects.filter(pk=run.pk).update(active_seconds=5)
        self.assertTrue(dispatcher.apply_decisions(run, [ApprovalDecision(row.id, True)]))
        self.fake.reply("Created VAT.")
        self.assertEqual(self.advance(), "completed")
        run = self.assert_finished("completed")
        self.assertEqual(run.started_at, started_at)
        self.assertGreaterEqual(run.active_seconds, 5)
        self.assertEqual([t.name for t in taxes.list_taxes().items], ["VAT"])
        row.refresh_from_db()
        self.assertEqual((row.status, row.decided_by), ("succeeded", DecisionSource.USER))
        self.assertEqual(run_statuses(run), ["running", "awaiting_approval", "running",
                                             "completed"])
        self.assertEqual(self.compaction.points, [(0, False), (1, False)])
        [result] = last_blocks(self.fake.requests[1])
        self.assertEqual((result.tool_use_id, result.is_error), ("w", False))

    def test_denial_then_the_model_adapts(self):
        run, row = self.pause_on_create()
        dispatcher.apply_decisions(run, [ApprovalDecision(row.id, False,
                                                          reason="Use 16% instead.")])
        self.fake.reply("Understood; nothing was created.")
        self.assertEqual(self.advance(), "completed")
        self.assert_finished("completed")
        self.assertEqual(taxes.list_taxes().items, ())
        [result] = last_blocks(self.fake.requests[1])
        self.assertTrue(result.is_error)
        self.assertIn(DECLINED.format(reason="Use 16% instead."), result.content)


class RefusedToolTests(LoopTestCase, TestCase):
    def test_a_policy_denied_tool_is_not_offered_and_a_call_to_it_is_refused(self):
        ToolPolicy.objects.create(tool_name="tax_delete", rule="deny")
        tax = taxes.create_tax({"name": "VAT", "rate": "0.15"})
        self.fake.call("tax_delete", {"tax_id": tax.id}, id="d").reply("I cannot delete it.")
        self.advance()
        self.assert_finished("completed")
        self.assertNotIn("tax_delete", [spec.name for spec in self.fake.requests[0].tools])
        self.assertEqual(len(taxes.list_taxes().items), 1)
        [row] = ToolCall.objects.filter(run=self.run_row)
        self.assertEqual((row.status, row.decided_by), ("denied", DecisionSource.POLICY))
        [result] = last_blocks(self.fake.requests[1])
        self.assertTrue(result.is_error)
        self.assertIn(POLICY_DENIED, result.content)


class StopReasonTests(LoopTestCase, TestCase):
    def test_max_tokens_without_tool_uses_fails(self):
        self.fake.reply("The answer is", stop=StopReason.MAX_TOKENS)
        self.assertEqual(self.advance(), "failed")
        run = self.assert_finished("failed", MAX_TOKENS_MESSAGE)
        self.assertEqual(self.conversation.messages.filter(role="assistant").count(), 1)
        self.assertEqual(event_rows(run, "run.error"), [
            ("run.error", {"message": MAX_TOKENS_MESSAGE, "retryable": False, "v": 1})])
        self.assertEqual(run_statuses(run)[-1], "failed")
        self.assertIsNotNone(run.finished_at)

    def test_max_tokens_with_tool_uses_continues(self):
        raw = '{"name": "VA'
        cut = ToolUseBlock("t", "tax_create", {}, invalid_arguments=raw)
        self.fake.script([Completed(Message("assistant", [cut]), StopReason.MAX_TOKENS,
                                    DEFAULT_USAGE)])
        self.fake.reply("My call was cut off.")
        self.assertEqual(self.advance(), "completed")
        self.assert_finished("completed")
        [row] = ToolCall.objects.filter(run=self.run_row)
        self.assertEqual((row.status, row.decided_by), ("failed", DecisionSource.VALIDATION))
        [result] = last_blocks(self.fake.requests[1])
        self.assertTrue(result.is_error)
        self.assertIn(INVALID_ARGUMENTS.format(raw=raw), result.content)

    def test_refused_fails_without_running_its_tool_uses(self):
        use = ToolUseBlock("r", "tax_create", {"name": "VAT", "rate": "0.15"})
        self.fake.script([Completed(Message("assistant", [TextBlock("No."), use]),
                                    StopReason.REFUSED, DEFAULT_USAGE)])
        self.assertEqual(self.advance(), "failed")
        run = self.assert_finished("failed", REFUSED_MESSAGE)
        self.assertEqual(self.conversation.messages.filter(role="assistant").count(), 1)
        self.assertFalse(ToolCall.objects.filter(run=run).exists())
        self.assertEqual(taxes.list_taxes().items, ())
        self.assertEqual(event_rows(run, "run.error")[0][1]["message"], REFUSED_MESSAGE)
