"""Opt-in model acceptance with fake web I/O, using the established live harness.

The phase's test_web_* ownership prefix is retained; @live_test supplies the same
credential gate as test_live_*. No external search or page request is ever made.
"""

from unittest.mock import Mock, patch

from django.test import TestCase, override_settings

from agent.models import AgentSettings, Conversation, Run, ToolCall, ToolPolicy
from agent.runtime import runs
from agent.tests.live import live_connection, live_test, live_values
from agent.tests.support import make_user
from agent.tests.web_support import isolate_future_phases
from agent.tools.registry import static_tools
from agent.tools.web import search
from agent.tools.web.fetch import FetchedPage


@live_test
@override_settings(AGENT={"RUN_INLINE": True, "RETRY_BACKOFF_S": (10, 30)})
class LiveWebTests(TestCase):
    def test_search_then_read_result(self):
        isolate_future_phases(self)
        backend = Mock()
        backend.search.return_value = [search.SearchHit("Fixture supplier", "https://example.org/supplier", "Read details")]
        self.addCleanup(search.register_backend("fixture", lambda settings: backend))
        settings = AgentSettings.load()
        settings.search_backend = "fixture"
        settings.save()
        for tool in static_tools():
            if tool.name not in ("web_search", "web_fetch"):
                ToolPolicy.objects.create(tool_name=tool.name, rule="deny")
        conversation = Conversation.objects.create(owner=make_user(), connection=live_connection(),
            model=live_values()["MODEL_ID"], use_memory=False)
        page = FetchedPage("https://example.org/supplier", "https://example.org/supplier", 200,
                           "text/plain", "The supplier's minimum order is 37 units.", False)
        with patch("agent.tools.web.fetch.fetch_page", return_value=page) as fetch:
            with self.captureOnCommitCallbacks(execute=True):
                run = runs.send_message(conversation,
                    "Search for Fixture supplier, then use web_fetch to read the result URL and tell me its minimum order.")
        run = Run.objects.get(pk=run.pk)
        self.assertEqual((run.status, run.error), ("completed", ""))
        self.assertTrue(run.tainted)
        self.assertTrue(ToolCall.objects.filter(run=run, name="web_search", status="succeeded").exists())
        self.assertTrue(ToolCall.objects.filter(run=run, name="web_fetch", status="succeeded").exists())
        self.assertTrue(fetch.called)
        self.assertEqual(fetch.call_args.args[0], page.url)
        final_message = conversation.messages.filter(role="assistant").order_by("-seq").first()
        self.assertIsNotNone(final_message)
        answer = " ".join(block.get("text", "") for block in final_message.content
                          if block.get("type") == "text")
        self.assertRegex(answer, r"\b37\b", "The final answer must report the fetched minimum order.")
