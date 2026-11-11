"""Run control: cancel and resume (SPEC 7.1, 7.6, 12)."""

from datetime import timedelta

from django.utils import timezone

from agent.llm.types import ToolResultBlock, ToolUseBlock, Usage, content_from_json
from agent.models import Run, ToolCall
from agent.models.choices import RunStatus
from agent.runtime import runs
from agent.runtime.dispatcher import NOT_EXECUTED
from agent.runtime.events import EventWriter
from agent.tests.support import (DEFAULT_USAGE, add_message, assistant_calls,
                                 make_connection, make_conversation, make_run, run_statuses)
from agent.tests.test_runs import RunsCase


class CancelTests(RunsCase):
    def test_queued_and_running_runs_are_flagged_for_the_worker(self):
        for status in (RunStatus.QUEUED, RunStatus.RUNNING):
            with self.subTest(status):
                run = make_run(make_conversation(use_memory=False), status=status)
                returned = runs.cancel(run)
                self.assertEqual((returned.status, returned.cancel_requested), (status, True))
                self.assertIsNone(returned.finished_at)
                self.assertEqual(Run.objects.get(pk=run.pk).cancel_requested, True)
                self.assertEqual(runs.cancel(run).status, status)  # idempotent

    def test_a_run_awaiting_approval_is_cancelled_at_once(self):
        run = make_run(self.conversation, status=RunStatus.AWAITING_APPROVAL)
        EventWriter(run.id).status("awaiting_approval")
        message = assistant_calls(self.conversation, ToolUseBlock("w", "tax_create", {}))
        pending = ToolCall.objects.create(run=run, message_seq=message.seq, tool_use_id="w",
                                          name="tax_create", source="erp", risk="write",
                                          status="pending_approval")
        returned = runs.cancel(run)
        self.assertEqual((returned.status, returned.cancel_requested),
                         (RunStatus.CANCELLED, True))
        self.assertIsNotNone(returned.finished_at)
        self.assertEqual(run_statuses(returned), ["awaiting_approval", "cancelled"])
        self.assertEqual(ToolCall.objects.get(pk=pending.pk).status, "pending_approval")
        self.assertEqual(self.conversation.messages.count(), 1)  # answered later
        again = runs.cancel(run)
        self.assertEqual(again.status, RunStatus.CANCELLED)
        self.assertEqual(run_statuses(again), ["awaiting_approval", "cancelled"])

    def test_stopped_runs_do_not_change(self):
        for status in (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED,
                       RunStatus.INTERRUPTED):
            with self.subTest(status):
                run = make_run(make_conversation(use_memory=False), status=status)
                returned = runs.cancel(run)
                self.assertEqual((returned.status, returned.cancel_requested), (status, False))
                self.assertFalse(returned.events.exists())


class ResumeTests(RunsCase):
    def stopped_run(self, status=RunStatus.FAILED, **fields):
        add_message(self.conversation, "user", "Create VAT.")
        started = timezone.now() - timedelta(minutes=10)
        defaults = dict(error="step limit reached", steps=40, active_seconds=800,
                        finished_at=timezone.now(), cancel_requested=True,
                        usage=Usage(900, 80).to_json(), tainted=True, started_at=started)
        return make_run(self.conversation, status=status, **(defaults | fields))

    def test_a_failed_run_is_reset_and_queued_after_commit(self):
        run = self.stopped_run()
        assistant_calls(self.conversation, ToolUseBlock("o", "tax_list", {}))
        self.fake.reply("Continuing.")
        with self.captureOnCommitCallbacks() as callbacks:
            returned = runs.resume(run)
        self.assertEqual(
            (returned.status, returned.error, returned.finished_at, returned.cancel_requested,
             returned.steps, returned.active_seconds, returned.active_since),
            (RunStatus.QUEUED, "", None, False, 0, 0, None))
        self.assertEqual(returned.usage, Usage(900, 80).to_json())
        self.assertTrue(returned.tainted)
        self.assertEqual(returned.started_at, run.started_at)
        self.assertEqual(run_statuses(returned), ["queued"])
        last = self.conversation.messages.order_by("-seq").first()
        [answer] = content_from_json(last.content)
        self.assertIsInstance(answer, ToolResultBlock)
        self.assertIn(NOT_EXECUTED, answer.content)
        self.assertEqual(self.fake.requests, [])
        for callback in callbacks:
            callback()
        finished = Run.objects.get(pk=run.pk)
        self.assertEqual((finished.status, finished.steps), (RunStatus.COMPLETED, 1))
        self.assertEqual(finished.usage, (Usage(900, 80) + DEFAULT_USAGE).to_json())
        self.fake.assert_exhausted()

    def test_an_interrupted_run_can_be_resumed(self):
        run = self.stopped_run(RunStatus.INTERRUPTED, error="", finished_at=None)
        with self.captureOnCommitCallbacks():
            self.assertEqual(runs.resume(run).status, RunStatus.QUEUED)

    def test_only_failed_or_interrupted_runs_are_resumable(self):
        for status in (RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.AWAITING_APPROVAL,
                       RunStatus.COMPLETED, RunStatus.CANCELLED):
            with self.subTest(status):
                run = make_run(make_conversation(use_memory=False), status=status)
                with self.assertRaises(runs.NotResumable) as caught:
                    runs.resume(run)
                self.assertEqual(caught.exception.status_code, 409)
                self.assertEqual(Run.objects.get(pk=run.pk).status, status)

    def test_only_the_latest_run_is_resumable(self):
        run = self.stopped_run()
        later = make_run(self.conversation, status=RunStatus.COMPLETED)
        Run.objects.filter(pk=later.pk).update(created_at=run.created_at + timedelta(seconds=1))
        with self.assertRaises(runs.NotResumable):
            runs.resume(run)
        self.assertEqual(Run.objects.get(pk=run.pk).status, RunStatus.FAILED)

    def test_latest_means_created_last_not_the_highest_id(self):
        run = self.stopped_run()
        older = make_run(self.conversation, status=RunStatus.COMPLETED)  # higher id
        Run.objects.filter(pk=older.pk).update(created_at=run.created_at - timedelta(hours=1))
        with self.captureOnCommitCallbacks():
            self.assertEqual(runs.resume(run).status, RunStatus.QUEUED)

    def test_the_connection_must_be_usable(self):
        run = self.stopped_run()
        self.conversation.connection = make_connection(enabled=False)
        self.conversation.save()
        run.refresh_from_db()
        with self.assertRaises(runs.ConnectionUnusable):
            runs.resume(run)
        self.assertEqual(Run.objects.get(pk=run.pk).status, RunStatus.FAILED)

    def test_an_active_run_elsewhere_refuses_and_nothing_survives(self):
        run = self.stopped_run()
        assistant_calls(self.conversation, ToolUseBlock("o", "tax_list", {}))
        active = make_run(self.conversation, status=RunStatus.QUEUED)
        Run.objects.filter(pk=active.pk).update(created_at=run.created_at - timedelta(hours=1))
        messages_before = self.conversation.messages.count()
        with self.assertRaises(runs.RunActive) as caught:
            runs.resume(run)
        self.assertEqual(caught.exception.status_code, 409)
        after = Run.objects.get(pk=run.pk)
        self.assertEqual((after.status, after.steps), (RunStatus.FAILED, 40))
        self.assertEqual(self.conversation.messages.count(), messages_before)
        self.assertFalse(after.events.exists())
