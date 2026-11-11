"""loop.advance: cancellation, limits, the claim, resume after ``interrupted``, repair of
an orphaned ``tool_use``, and failures (SPEC 7.1, 7.2, 7.5, 7.6, 6.5)."""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from agent.llm.types import TextBlock, ToolResultBlock, ToolUseBlock, Usage
from agent.models import AgentSettings, Run, ToolCall
from agent.models.choices import RunStatus
from agent.runtime import runs
from agent.runtime.dispatcher import NOT_EXECUTED, OUTCOME_UNKNOWN
from agent.runtime.limits import STEP_LIMIT_MESSAGE, TIME_LIMIT_MESSAGE
from agent.tests.support import (DEFAULT_USAGE, LoopTestCase, add_message, assistant_calls,
                                 cancel_at, event_rows, make_connection, make_conversation,
                                 make_run, run_statuses)
from backend.services import taxes

INTERNAL_ERROR = "internal error"


class CancelTests(LoopTestCase, TestCase):
    def test_a_cancel_requested_before_the_run_starts(self):
        Run.objects.filter(pk=self.run_row.pk).update(cancel_requested=True)
        self.assertEqual(self.advance(), "cancelled")
        run = self.assert_finished("cancelled")
        self.assertEqual(self.fake.requests, [])
        self.assertIsNotNone(run.finished_at)
        self.assertIsNone(run.active_since)
        self.assertEqual(run_statuses(run)[-1], "cancelled")
        self.assertEqual(event_rows(run, "run.error"), [])

    def test_cancel_mid_stream_keeps_the_partial_text(self):
        self.fake.reply(["Working ", "on ", "it"], before_event=cancel_at(self.run_row, 1))
        self.assertEqual(self.advance(), "cancelled")
        run = self.assert_finished("cancelled")
        [reply] = self.conversation.messages.filter(role="assistant")
        self.assertTrue("Working on it".startswith(reply.content[0]["text"]))
        self.assertEqual(run_statuses(run), ["running", "cancelled"])
        self.assertEqual(event_rows(run, "run.error"), [])

    def test_cancel_during_the_step_after_a_tool_call(self):
        def cancel(position, event):
            if position == 0:  # first event of the second turn
                Run.objects.filter(pk=self.run_row.pk).update(cancel_requested=True)

        self.fake.call("tax_list", {}, id="l")
        self.fake.reply(["Never ", "seen"], before_event=cancel)
        self.assertEqual(self.advance(), "cancelled")
        self.assert_finished("cancelled")
        self.assertEqual(ToolCall.objects.get(run=self.run_row).status, "succeeded")


class LimitTests(LoopTestCase, TestCase):
    def set_limits(self, **limits):
        settings = AgentSettings.load()
        settings.limits = limits
        settings.save()

    def test_step_limit_answers_the_requested_calls_first(self):
        self.set_limits(max_steps=2)
        self.fake.call("tax_list", {}, id="a").call("tax_list", {"page": 1}, id="b")
        self.assertEqual(self.advance(), "failed")
        run = self.assert_finished("failed", STEP_LIMIT_MESSAGE)
        self.assertEqual(run.steps, 2)
        self.assertEqual([r.status for r in ToolCall.objects.filter(run=run).order_by("id")],
                         ["succeeded", "succeeded"])
        last = self.conversation.messages.order_by("-seq").first()
        self.assertEqual((last.role, last.content[0]["tool_use_id"]), ("user", "b"))
        self.assertEqual(event_rows(run, "run.error"), [
            ("run.error", {"message": STEP_LIMIT_MESSAGE, "retryable": False, "v": 1})])
        self.assertEqual(run_statuses(run)[-1], "failed")
        self.assertEqual(self.compaction.points, [(0, False), (1, False)])

    def test_time_limit_counts_stored_active_time(self):
        self.set_limits(max_run_seconds=900)
        Run.objects.filter(pk=self.run_row.pk).update(active_seconds=1_000)
        self.assertEqual(self.advance(), "failed")
        self.assert_finished("failed", TIME_LIMIT_MESSAGE)
        self.assertEqual(self.fake.requests, [])
        self.assertEqual(self.compaction.calls, [])

    def test_waiting_time_does_not_count(self):
        self.set_limits(max_run_seconds=60)
        Run.objects.filter(pk=self.run_row.pk).update(
            status=RunStatus.AWAITING_APPROVAL, active_seconds=10,
            started_at=timezone.now() - timedelta(hours=2))
        self.fake.reply("Done.")
        self.assertEqual(self.advance(), "completed")
        self.assert_finished("completed")

    def test_approved_calls_run_before_a_limit_ends_the_run(self):
        self.set_limits(max_run_seconds=900)
        message = assistant_calls(self.conversation, ToolUseBlock(
            "w", "tax_create", {"name": "VAT", "rate": "0.15"}))
        Run.objects.filter(pk=self.run_row.pk).update(status=RunStatus.AWAITING_APPROVAL,
                                                      active_seconds=1_000)
        ToolCall.objects.create(run=self.run_row, message_seq=message.seq, tool_use_id="w",
                                name="tax_create", source="erp", risk="write",
                                arguments={"name": "VAT", "rate": "0.15"}, status="approved",
                                decided_by="user")
        self.assertEqual(self.advance(), "failed")
        self.assert_finished("failed", TIME_LIMIT_MESSAGE)
        self.assertEqual([t.name for t in taxes.list_taxes().items], ["VAT"])
        last = self.conversation.messages.order_by("-seq").first()
        self.assertEqual((last.role, last.content[0]["tool_use_id"]), ("user", "w"))


class ClaimTests(LoopTestCase, TestCase):
    def test_runs_that_are_not_claimable_are_left_alone(self):
        for status in (RunStatus.RUNNING, RunStatus.COMPLETED, RunStatus.FAILED,
                       RunStatus.CANCELLED, RunStatus.INTERRUPTED):
            with self.subTest(status):
                run = make_run(make_conversation(use_memory=False), status=status, steps=3)
                self.assertEqual(self.advance(run), status)
                after = self.reload(run)
                self.assertEqual((after.status, after.steps, after.started_at),
                                 (status, 3, None))
                self.assertFalse(after.events.exists())
        self.assertEqual(self.fake.requests, [])

    def test_a_second_claim_keeps_the_first_start_time(self):
        started = timezone.now() - timedelta(minutes=5)
        Run.objects.filter(pk=self.run_row.pk).update(status=RunStatus.AWAITING_APPROVAL,
                                                      started_at=started)
        self.fake.reply("Done.")
        self.advance()
        run = self.assert_finished("completed")
        self.assertEqual(run.started_at, started)


@override_settings(AGENT={"RUN_INLINE": True})
class ResumeAndRepairTests(LoopTestCase, TestCase):
    def test_resume_after_interrupted(self):
        message = assistant_calls(self.conversation, ToolUseBlock(
            "w", "tax_create", {"name": "VAT", "rate": "0.15"}))
        ToolCall.objects.create(run=self.run_row, message_seq=message.seq, tool_use_id="w",
                                name="tax_create", source="erp", risk="write",
                                status="running", decided_by="mode")
        usage = Usage(500, 40).to_json()
        Run.objects.filter(pk=self.run_row.pk).update(
            status=RunStatus.INTERRUPTED, steps=7, active_seconds=50, usage=usage,
            tainted=True, started_at=timezone.now())
        self.fake.reply("I will check the tax list before creating it again.")
        with self.captureOnCommitCallbacks(execute=True):
            runs.resume(self.reload())
        run = self.assert_finished("completed")
        self.assertEqual(run.steps, 1)
        self.assertTrue(run.tainted)
        self.assertEqual(run.usage, (Usage(500, 40) + DEFAULT_USAGE).to_json())
        [result] = self.fake.requests[0].messages[-1].content
        self.assertEqual(result.tool_use_id, "w")
        self.assertTrue(result.is_error)
        self.assertIn(OUTCOME_UNKNOWN, result.content)
        self.assertEqual(ToolCall.objects.get(tool_use_id="w").status, "failed")

    def test_an_orphaned_tool_use_is_answered_before_the_next_message(self):
        assistant_calls(self.conversation, ToolUseBlock("o", "tax_list", {}))
        Run.objects.filter(pk=self.run_row.pk).update(status=RunStatus.CANCELLED,
                                                      finished_at=timezone.now())
        self.fake.reply("Here is the list.")
        with self.captureOnCommitCallbacks(execute=True):
            new_run = runs.send_message(self.conversation, "Try again")
        self.assert_finished("completed", run=new_run)
        blocks = [(m.role, b) for m in self.fake.requests[0].messages for b in m.content]
        results = [i for i, (_, b) in enumerate(blocks) if isinstance(b, ToolResultBlock)]
        text = blocks.index(("user", TextBlock("Try again")))
        self.assertEqual(len(results), 1)
        orphan = blocks[results[0]][1]
        self.assertEqual((orphan.tool_use_id, orphan.is_error), ("o", True))
        self.assertIn(NOT_EXECUTED, orphan.content)
        self.assertLess(results[0], text)
        self.assertEqual(ToolCall.objects.get(tool_use_id="o").status, 'failed')


class FailureTests(LoopTestCase, TestCase):
    def fails_before_any_model_call(self, conversation):
        add_message(conversation, "user", "Hi")
        run = make_run(conversation)
        self.assertEqual(self.advance(run), "failed")
        run = self.reload(run)
        self.assertEqual(run.status, "failed")
        self.assertTrue(run.error.strip())
        self.assertNotEqual(run.error, INTERNAL_ERROR)
        self.assertEqual(len(event_rows(run, "run.error")), 1)
        self.assertEqual(run_statuses(run)[-1], "failed")
        self.assertEqual(self.fake.requests, [])
        return run

    def test_unusable_connections_fail_with_an_actionable_message(self):
        def undecryptable():
            connection = make_connection()
            connection.encrypted_api_key = "not-a-fernet-token"
            connection.save()
            return connection

        cases = {
            "removed": lambda: None,
            "disabled": lambda: make_connection(enabled=False),
            "unknown kind": lambda: make_connection(provider="no_such_kind"),
            "undecryptable key": undecryptable,
            "url policy": lambda: make_connection(base_url="http://8.8.8.8/v1"),
        }
        for label, connection in cases.items():
            with self.subTest(label):
                self.fails_before_any_model_call(
                    make_conversation(connection=connection(), use_memory=False))

    def test_a_provider_error_fails_the_run(self):
        self.fake.fail("auth", "The API key was rejected.")
        self.assertEqual(self.advance(), "failed")
        run = self.reload()
        self.assertEqual(run.status, "failed")
        self.assertIn("The API key was rejected.", run.error)
        self.assertEqual(event_rows(run, "run.error"), [
            ("run.error", {"message": run.error, "retryable": False, "v": 1})])
        self.fake.assert_exhausted()

    def test_retries_then_fails_as_retryable(self):
        self.fake.fail("rate_limit").fail("rate_limit").fail("rate_limit", "Busy.")
        self.assertEqual(self.advance(), "failed")
        run = self.reload()
        self.assertIn("Busy.", run.error)
        self.assertEqual(event_rows(run, "run.error")[-1][1],
                         {"message": run.error, "retryable": True, "v": 1})
        self.assertAlmostEqual(sum(c.args[0] for c in self.sleep.call_args_list), 8)
        self.fake.assert_exhausted()

    def test_context_too_long_compacts_once_and_retries(self):
        self.fake.fail("context_too_long", "Too long.").reply("Fits now.")
        self.assertEqual(self.advance(), "completed")
        self.assert_finished("completed")
        self.assertEqual(self.compaction.points, [(0, False), (1, True)])
        self.assertEqual(self.compaction.calls[1]["context_window"], 32_000)

    def test_context_too_long_twice_fails(self):
        self.fake.fail("context_too_long", "Too long.").fail("context_too_long", "Too long.")
        self.assertEqual(self.advance(), "failed")
        run = self.reload()
        self.assertIn("Too long.", run.error)
        self.assertEqual([force for _, force in self.compaction.points].count(True), 1)
        self.fake.assert_exhausted()

    def test_an_unexpected_exception_is_logged_and_fails_the_run(self):
        from agent.tests.support import stand_in_for_later_phases

        stand_in_for_later_phases(self, fake=self.fake,
                                  compaction_error=RuntimeError("compaction exploded"))
        with self.assertLogs("agent", level="ERROR"):
            self.assertEqual(self.advance(), "failed")
        run = self.assert_finished("failed", INTERNAL_ERROR)
        self.assertEqual(event_rows(run, "run.error")[0][1]["message"], INTERNAL_ERROR)
        self.assertIsNone(run.active_since)
