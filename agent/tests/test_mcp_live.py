"""Opt-in live acceptance for MCP: a real model uses a tool of a real local MCP server.

Skipped unless BASE_URL, API_KEY and MODEL_ID are set (``agent.tests.live``). One whole run,
one task, as few model calls as the task allows: the model calls ``lookup_code`` of the
stdio fixture server (a local child process, started through the real transport) and reports
the code. Behaviour is asserted, not wording: which tool was called with what argument, how
the run ended, and that the tool's answer (which the model cannot guess) is in the reply.
Naming follows the other phases' ``test_<area>_live`` modules; the web is never called.
"""

from django.test import TestCase, override_settings

from agent.models import Conversation, ToolCall, ToolPolicy
from agent.runtime import runs
from agent.tests.live import live_connection, live_test, live_values
from agent.tests.mcp_support import FIXTURE_TOOL_NAMES, new_hub, patch_hub, stdio_server
from agent.tests.support import make_user, stand_in_for_later_phases
from agent.tools.registry import static_tools


@live_test
@override_settings(AGENT={"RUN_INLINE": True, "RETRY_BACKOFF_S": (10, 30),
                          "LIMITS": {"max_steps": 6}})
class LiveMcpTests(TestCase):
    def test_the_model_calls_an_mcp_tool_and_uses_its_answer(self):
        stand_in_for_later_phases(self)
        hub = new_hub(self)  # the SDK's stdio transport, a real child process
        patch_hub(self, hub)
        server = stdio_server("fixture", approval="auto",
                              disabled_tools=sorted(FIXTURE_TOOL_NAMES - {"lookup_code"}))
        self.assertTrue(hub.refresh(server).ok)  # local; the model is not involved yet
        for tool in static_tools():
            ToolPolicy.objects.create(tool_name=tool.name, rule="deny")
        conversation = Conversation.objects.create(
            owner=make_user(), connection=live_connection(),
            model=live_values()["MODEL_ID"], use_memory=False)
        with self.captureOnCommitCallbacks(execute=True):
            run = runs.send_message(
                conversation, "Use the lookup_code tool to get the code for the item 'widget', "
                              "then tell me the code.")
        run.refresh_from_db()
        self.assertEqual((run.status, run.error), ("completed", ""))
        self.assertTrue(run.tainted)
        calls = ToolCall.objects.filter(run=run, name="mcp__fixture__lookup_code",
                                        status="succeeded")
        self.assertTrue(calls.exists(), list(ToolCall.objects.filter(run=run).values_list(
            "name", "status", "error")))
        self.assertEqual(calls.first().arguments["item"].lower(), "widget")
        final = conversation.messages.filter(role="assistant").order_by("-seq").first()
        answer = " ".join(block.get("text", "") for block in final.content)
        self.assertIn("ZX-WIDGET-4417", answer.upper())
