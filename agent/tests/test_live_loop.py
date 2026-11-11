"""Live tier: whole runs through the loop against a real model (SPEC 17).

Skipped unless BASE_URL, API_KEY and MODEL_ID are set. Hosted free models are tightly
rate-limited, so each test makes as few model calls as the task allows: short prompts,
and only the taxes tools offered (every other tool gets a ``deny`` policy, which also
keeps the request small). Retries of rate limits wait longer than the default backoff.

Assertions are about behaviour, never wording: which tools ran with which arguments, what
the database holds afterwards, and how the run ended. The model may read before it
writes, so the tests do not fix the number or order of calls.
"""

from decimal import Decimal

from django.test import TestCase, override_settings

from agent.models import Conversation, Run, ToolCall, ToolPolicy
from agent.models.choices import RunStatus
from agent.runtime import runs
from agent.runtime.dispatcher import ApprovalDecision
from agent.tests.live import live_connection, live_test, live_values
from agent.tests.support import make_user, stand_in_for_later_phases
from agent.tools.registry import static_tools
from backend.services import taxes

OFFERED = ("tax_list", "tax_create")
MAX_APPROVAL_ROUNDS = 3


def taxes_named(name):
    return [tax for tax in taxes.list_taxes(search=name).items if tax.name == name]


@live_test
@override_settings(AGENT={"RUN_INLINE": True, "RETRY_BACKOFF_S": (10, 30)})
class LiveLoopTests(TestCase):
    def setUp(self):
        stand_in_for_later_phases(self)
        for tool in static_tools():
            if tool.name not in OFFERED:
                ToolPolicy.objects.create(tool_name=tool.name, rule="deny")
        self.connection = live_connection()

    def conversation(self, mode="auto"):
        return Conversation.objects.create(
            owner=make_user(), connection=self.connection, model=live_values()["MODEL_ID"],
            permission_mode=mode, use_memory=False)

    def send(self, conversation, text) -> Run:
        with self.captureOnCommitCallbacks(execute=True):
            run = runs.send_message(conversation, text)
        return Run.objects.get(pk=run.pk)

    def calls(self, run, name, status="succeeded"):
        return list(ToolCall.objects.filter(run=run, name=name, status=status))

    def assert_completed(self, run):
        self.assertEqual((run.status, run.error), (RunStatus.COMPLETED, ""))

    def test_read_task(self):
        taxes.create_tax({"name": "Live VAT", "rate": "0.15"})
        run = self.send(self.conversation(),
                        "Use tax_list to find the tax profile named Live VAT and tell me its rate.")
        self.assert_completed(run)
        self.assertTrue(self.calls(run, "tax_list"))
        self.assertFalse(ToolCall.objects.filter(run=run, name="tax_create").exists())
        self.assertEqual(len(taxes.list_taxes().items), 1)

    def test_write_task(self):
        run = self.send(self.conversation(),
                        'Create a tax profile named "Live Seven" with rate 0.07.')
        self.assert_completed(run)
        [created] = taxes_named("Live Seven")
        self.assertEqual(created.rate, Decimal("0.07"))
        [call] = self.calls(run, "tax_create")
        self.assertEqual(call.arguments["name"], "Live Seven")
        self.assertEqual(Decimal(str(call.arguments["rate"])), Decimal("0.07"))

    def test_approval_task_in_ask_mode(self):
        run = self.send(self.conversation(mode="ask"),
                        'Create a tax profile named "Live Approved" with rate 0.05.')
        self.assertEqual(run.status, RunStatus.AWAITING_APPROVAL)
        self.assertEqual(taxes_named("Live Approved"), [])
        pending = self.calls(run, "tax_create", status="pending_approval")
        self.assertEqual(len(pending), 1)
        for _ in range(MAX_APPROVAL_ROUNDS):
            if run.status != RunStatus.AWAITING_APPROVAL:
                break
            decisions = [ApprovalDecision(call.id, approve=True) for call in
                         ToolCall.objects.filter(run=run, status="pending_approval")]
            with self.captureOnCommitCallbacks(execute=True):
                runs.approve(run, decisions)
            run = Run.objects.get(pk=run.pk)
        self.assert_completed(run)
        [created] = taxes_named("Live Approved")
        self.assertEqual(created.rate, Decimal("0.05"))
        self.assertEqual(ToolCall.objects.get(pk=pending[0].pk).status, "succeeded")
