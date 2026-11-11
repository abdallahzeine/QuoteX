"""Phase 4 search selection and real handler contracts; no external I/O."""

import builtins
from unittest.mock import Mock, patch

from django.test import TestCase, override_settings

from agent.models import AgentSettings
from agent.security import crypto
from agent.tests.support import make_conversation, tool_context
from agent.tests.web_support import block_network
from agent.tools.registry import build_catalogue, describe_catalogue
from agent.tools.web import search


class SearchSelectionTests(TestCase):
    def setUp(self):
        block_network(self)

    def register(self, kind, factory):
        restore = search.register_backend(kind, factory)
        self.addCleanup(restore)
        return restore

    def test_registration_replacement_and_restoration(self):
        settings = AgentSettings(search_backend="fixture")
        first, second = Mock(), Mock()
        self.register("fixture", lambda settings: first)
        restore = self.register("fixture", lambda settings: second)
        self.assertIs(search.backend_from_settings(settings), second)
        restore()
        self.assertIs(search.backend_from_settings(settings), first)

    def test_restoring_new_registration_removes_it(self):
        restore = self.register("fixture", lambda settings: Mock())
        restore()
        self.assertIsNone(search.backend_from_settings(AgentSettings(search_backend="fixture")))

    def test_factory_receives_settings_and_may_decline(self):
        factory = Mock(return_value=None)
        self.register("fixture", factory)
        settings = AgentSettings(search_backend="fixture")
        self.assertIsNone(search.backend_from_settings(settings))
        factory.assert_called_once_with(settings)

    def test_default_needs_no_key_and_does_not_search(self):
        from agent.tools.web.backends.duckduckgo import DuckDuckGoBackend
        self.assertIsInstance(search.backend_from_settings(AgentSettings()), DuckDuckGoBackend)

    def test_unusable_settings(self):
        for kind in ("brave", "searxng", "unknown"):
            with self.subTest(kind=kind):
                self.assertIsNone(search.backend_from_settings(AgentSettings(search_backend=kind)))

    def test_brave_key_is_decrypted_before_backend_construction(self):
        settings = AgentSettings(search_backend="brave", encrypted_search_key=crypto.encrypt("fixture-key"))
        with patch("agent.tools.web.backends.brave.BraveBackend") as backend:
            self.assertIs(search.backend_from_settings(settings), backend.return_value)
        self.assertIn("fixture-key", str(backend.call_args))
        self.assertNotIn(settings.encrypted_search_key, str(backend.call_args))

    def test_decryption_failure_makes_backend_unusable(self):
        settings = AgentSettings(search_backend="brave", encrypted_search_key="not-a-token")
        self.assertIsNone(search.backend_from_settings(settings))

    def test_searxng_url_is_selected(self):
        settings = AgentSettings(search_backend="searxng", search_base_url="http://127.0.0.1:8080")
        with patch("agent.tools.web.backends.searxng.SearxngBackend") as backend:
            self.assertIs(search.backend_from_settings(settings), backend.return_value)
        self.assertIn(settings.search_base_url, str(backend.call_args))

    def test_non_ddg_selection_does_not_import_optional_ddgs(self):
        original = builtins.__import__

        def guarded(name, *args, **kwargs):
            if name == "ddgs" or name.startswith("ddgs."):
                self.fail("Selecting a non-DDG backend imported ddgs")
            return original(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=guarded):
            self.assertIsNone(search.backend_from_settings(AgentSettings(search_backend="unknown")))
            with patch("agent.tools.web.backends.brave.BraveBackend"):
                self.assertIsNotNone(search.backend_from_settings(AgentSettings(
                    search_backend="brave", encrypted_search_key=crypto.encrypt("fixture-key"))))

    def test_real_selector_drives_catalogue_without_later_phase_standins(self):
        self.register("fixture", lambda settings: Mock())
        settings = AgentSettings.load()
        settings.search_backend = "fixture"
        settings.save()
        conversation = make_conversation(use_memory=False)
        self.assertIsNotNone(build_catalogue(conversation).get("web_search"))
        self.assertTrue(next(e for e in describe_catalogue() if e.tool.name == "web_search").available)
        settings.search_backend = "unknown"
        settings.save()
        self.assertIsNone(build_catalogue(conversation).get("web_search"))
        entry = next(e for e in describe_catalogue() if e.tool.name == "web_search")
        self.assertFalse(entry.available)
        self.assertTrue(entry.reason)
        self.assertIsNotNone(build_catalogue(conversation).get("web_fetch"))


class SearchHandlerTests(TestCase):
    def setUp(self):
        block_network(self)
        self.backend = Mock()
        self.backend.search.return_value = [search.SearchHit(str(i), f"https://example.org/{i}", "snippet")
                                            for i in range(10)]
        self.addCleanup(search.register_backend("fixture", lambda settings: self.backend))
        settings = AgentSettings.load()
        settings.search_backend = "fixture"
        settings.save()

    def invoke(self, **args):
        return search.WEB_SEARCH.handler(tool_context(), {"query": "a & ب", **args})

    def test_default_and_result_contract(self):
        result = self.invoke()
        self.backend.search.assert_called_once_with("a & ب", 5)
        self.assertFalse(result.is_error)
        self.assertEqual(result.content, {"query": "a & ب", "results": [
            {"title": str(i), "url": f"https://example.org/{i}", "snippet": "snippet"} for i in range(5)]})
        self.assertEqual(result.summary, '5 results for "a & ب"')
        self.assertEqual(result.refs, ())

    @override_settings(AGENT={"WEB": {"search_max_results": 3}})
    def test_configured_default_and_explicit_count_cap(self):
        self.assertEqual(len(self.invoke().content["results"]), 3)
        self.backend.search.assert_called_with("a & ب", 3)
        self.assertEqual(len(self.invoke(max_results=2).content["results"]), 2)
        self.backend.search.assert_called_with("a & ب", 2)

    def test_empty_results(self):
        self.backend.search.return_value = []
        result = self.invoke()
        self.assertEqual(result.content["results"], [])
        self.assertEqual(result.summary, '0 results for "a & ب"')

    def test_search_failure_is_model_readable(self):
        self.backend.search.side_effect = search.SearchError("Search temporarily unavailable")
        result = self.invoke()
        self.assertTrue(result.is_error)
        self.assertIn("unavailable", result.content["error"])
        self.assertTrue(result.summary)
        self.assertEqual(result.refs, ())

    def test_missing_backend_is_error_result(self):
        settings = AgentSettings.load()
        settings.search_backend = "unknown"
        settings.save()
        result = self.invoke()
        self.assertTrue(result.is_error)
        self.assertTrue(result.content["error"])
