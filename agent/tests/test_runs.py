"""Run control, what the API's run endpoints call (SPEC 3.1, 5, 6.1, 7.1, 7.6, 12):
usable_connection, send_message, approve, cancel and resume.

Work is handed to the worker only after commit: ``captureOnCommitCallbacks`` shows the
hand-off, and with ``RUN_INLINE`` running the callbacks runs the loop in this thread.
"""

from django.test import TestCase, override_settings

from agent.llm.types import TextBlock, ToolResultBlock, ToolUseBlock, content_from_json
from agent.models import Conversation, Run, ToolCall
from agent.models.choices import RunStatus
from agent.runtime import runs
from agent.runtime.dispatcher import NOT_EXECUTED, ApprovalDecision
from agent.tests.support import (add_message, assistant_calls, install_fake_provider,
                                 make_connection, make_conversation, make_run,
                                 stand_in_for_later_phases)

ACTIVE = (RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.AWAITING_APPROVAL)


@override_settings(AGENT={"RUN_INLINE": True})
class RunsCase(TestCase):
    def setUp(self):
        self.fake = install_fake_provider(self)
        stand_in_for_later_phases(self, fake=self.fake)
        self.conversation = make_conversation(use_memory=False)

    def messages(self, conversation=None):
        rows = (conversation or self.conversation).messages.order_by("seq")
        return [(row.role, content_from_json(row.content)) for row in rows]


class UsableConnectionTests(RunsCase):
    def checked(self, supports_tools, model="fake-model"):
        connection = self.conversation.connection
        connection.last_check_ok = True
        connection.last_check_model = model
        connection.last_check_supports_tools = supports_tools
        connection.save()

    def test_a_working_or_untested_connection_is_returned(self):
        self.assertEqual(runs.usable_connection(self.conversation), self.conversation.connection)
        self.checked(True)
        self.assertEqual(runs.usable_connection(self.conversation), self.conversation.connection)
        self.checked(False, model="another-model")  # a different model was tested
        self.assertEqual(runs.usable_connection(self.conversation), self.conversation.connection)

    def test_refusals(self):
        removed = make_conversation(connection=None)
        disabled = make_conversation(connection=make_connection(name="Old", enabled=False))
        self.checked(False)
        cases = ((removed, runs.CONNECTION_REMOVED),
                 (disabled, runs.CONNECTION_DISABLED.format(name="Old")),
                 (self.conversation, runs.MODEL_CANNOT_CALL_TOOLS.format(model="fake-model")))
        for conversation, message in cases:
            with self.subTest(message):
                with self.assertRaises(runs.ConnectionUnusable) as caught:
                    runs.usable_connection(conversation)
                self.assertEqual(caught.exception.message, message)
                self.assertEqual(caught.exception.status_code, 409)


class SendMessageTests(RunsCase):
    def test_stores_the_message_and_queues_a_run_after_commit(self):
        self.fake.reply("Hello.")
        with self.captureOnCommitCallbacks() as callbacks:
            run = runs.send_message(self.conversation, "  Hi there  ")
        self.assertIsInstance(run, Run)
        self.assertEqual(Run.objects.get(pk=run.pk).status, RunStatus.QUEUED)
        self.assertEqual(self.fake.requests, [])  # nothing ran before the commit
        self.assertEqual(self.messages(), [("user", (TextBlock("Hi there"),))])
        self.assertEqual(Conversation.objects.get(pk=self.conversation.pk).title, "Hi there")
        for callback in callbacks:
            callback()
        self.assertEqual(Run.objects.get(pk=run.pk).status, RunStatus.COMPLETED)
        self.fake.assert_exhausted()

    def test_title_comes_from_the_first_message_only(self):
        long_text = "Create a quote for Acme with three widgets and the standard tax " * 2
        with self.captureOnCommitCallbacks():
            runs.send_message(self.conversation, long_text)
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.title, long_text.strip()[:60])
        titled = make_conversation(title="My title", use_memory=False)
        untitled = make_conversation(use_memory=False)
        add_message(untitled, "user", "earlier")
        with self.captureOnCommitCallbacks():
            runs.send_message(titled, "Hello")
            runs.send_message(untitled, "Hello again")
        self.assertEqual(Conversation.objects.get(pk=titled.pk).title, "My title")
        self.assertEqual(Conversation.objects.get(pk=untitled.pk).title, "")

    def test_empty_text_is_refused(self):
        with self.assertRaises(runs.InvalidMessage) as caught:
            runs.send_message(self.conversation, "   \n ")
        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(self.messages(), [])
        self.assertFalse(self.conversation.runs.exists())

    def test_one_active_run_per_conversation(self):
        for status in ACTIVE:
            with self.subTest(status):
                conversation = make_conversation(use_memory=False)
                make_run(conversation, status=status)
                with self.assertRaises(runs.RunActive) as caught:
                    runs.send_message(conversation, "Again")
                self.assertEqual(caught.exception.status_code, 409)
                self.assertEqual(conversation.messages.count(), 0)
                self.assertEqual(conversation.runs.count(), 1)

    def test_a_stopped_run_does_not_block_a_new_message(self):
        make_run(self.conversation, status=RunStatus.INTERRUPTED)
        with self.captureOnCommitCallbacks():
            run = runs.send_message(self.conversation, "Next")
        self.assertEqual(run.status, RunStatus.QUEUED)

    def test_an_unusable_connection_is_refused_before_anything_is_stored(self):
        conversation = make_conversation(connection=None)
        with self.assertRaises(runs.ConnectionUnusable):
            runs.send_message(conversation, "Hi")
        self.assertEqual(conversation.messages.count(), 0)
        self.assertFalse(conversation.runs.exists())

    def test_open_tool_uses_are_answered_before_the_new_message(self):
        add_message(self.conversation, "user", "List taxes.")
        assistant_calls(self.conversation, ToolUseBlock("o", "tax_list", {}))
        make_run(self.conversation, status=RunStatus.CANCELLED)
        with self.captureOnCommitCallbacks():
            runs.send_message(self.conversation, "Try again")
        roles = [role for role, _ in self.messages()]
        self.assertEqual(roles, ["user", "assistant", "user", "user"])
        [answer] = self.messages()[2][1]
        self.assertIsInstance(answer, ToolResultBlock)
        self.assertEqual((answer.tool_use_id, answer.is_error), ("o", True))
        self.assertIn(NOT_EXECUTED, answer.content)
        self.assertEqual(self.messages()[3][1], (TextBlock("Try again"),))


class ApproveTests(RunsCase):
    def setUp(self):
        super().setUp()
        add_message(self.conversation, "user", "Create two taxes.")
        message = assistant_calls(
            self.conversation,
            ToolUseBlock("a", "tax_create", {"name": "VAT", "rate": "0.15"}),
            ToolUseBlock("b", "tax_create", {"name": "Zero", "rate": "0"}))
        self.run_row = make_run(self.conversation, status=RunStatus.AWAITING_APPROVAL)
        self.calls = [ToolCall.objects.create(
            run=self.run_row, message_seq=message.seq, tool_use_id=use_id, name="tax_create",
            source="erp", risk="write", arguments=args, status="pending_approval",
            decided_by="mode") for use_id, args in (("a", {"name": "VAT", "rate": "0.15"}),
                                                     ("b", {"name": "Zero", "rate": "0"}))]

    def test_all_decided_submits_the_run_after_commit(self):
        self.fake.reply("Created VAT only.")
        with self.captureOnCommitCallbacks(execute=True):
            returned = runs.approve(self.run_row, [
                ApprovalDecision(self.calls[0].id, True),
                ApprovalDecision(self.calls[1].id, False, reason="Not needed")])
            self.assertEqual(returned.pk, self.run_row.pk)
            self.assertEqual(self.fake.requests, [])
        self.assertEqual(Run.objects.get(pk=self.run_row.pk).status, RunStatus.COMPLETED)
        self.assertEqual([c.status for c in ToolCall.objects.filter(run=self.run_row)
                          .order_by("id")], ["succeeded", "denied"])
        self.fake.assert_exhausted()

    def test_a_partial_decision_waits_for_the_rest(self):
        with self.captureOnCommitCallbacks(execute=True):
            returned = runs.approve(self.run_row, [ApprovalDecision(self.calls[0].id, True)])
        self.assertEqual(returned.status, RunStatus.AWAITING_APPROVAL)
        self.assertEqual(Run.objects.get(pk=self.run_row.pk).status,
                         RunStatus.AWAITING_APPROVAL)
        self.assertEqual(self.fake.requests, [])

    def test_refusals(self):
        with self.assertRaises(runs.InvalidDecision) as caught:
            runs.approve(self.run_row, [ApprovalDecision(99_999, True)])
        self.assertEqual(caught.exception.status_code, 400)
        Run.objects.filter(pk=self.run_row.pk).update(status=RunStatus.RUNNING)
        self.run_row.refresh_from_db()
        with self.assertRaises(runs.NotAwaitingApproval) as caught:
            runs.approve(self.run_row, [ApprovalDecision(self.calls[0].id, True)])
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(ToolCall.objects.get(pk=self.calls[0].pk).status, "pending_approval")
