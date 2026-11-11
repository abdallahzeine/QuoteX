"""App skeleton, settings defaults and integration lines (SPEC 4.1, 15, 16.1)."""

from unittest import mock

from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

import agent
from agent.conf import DEFAULTS, agent_conf


class PackageTests(SimpleTestCase):
    def test_version_markers(self):
        self.assertRegex(agent.__version__, r"^\d+\.\d+\.\d+$")
        self.assertEqual(agent.REQUIRES_SERVICE_API, 1)

    def test_app_is_installed(self):
        config = apps.get_app_config("agent")
        self.assertEqual(config.name, "agent")
        self.assertEqual(config.default_auto_field, "django.db.models.BigAutoField")

    def test_api_urls_are_mounted_above_the_spa_catch_all(self):
        from agent.api import urls as agent_urls
        from main import urls as main_urls

        self.assertEqual(agent_urls.app_name, "agent")
        patterns = main_urls.urlpatterns
        agent_index = next(
            index for index, entry in enumerate(patterns)
            if getattr(entry, "namespace", None) == "agent"
        )
        self.assertEqual(str(patterns[agent_index].pattern), "api/agent/")
        catch_all = [
            index for index, entry in enumerate(patterns)
            if getattr(getattr(entry, "callback", None), "__name__", "") == "serve_frontend"
        ]
        self.assertTrue(catch_all)
        self.assertLess(agent_index, min(catch_all))


class ServiceApiCheckTests(SimpleTestCase):
    def test_matching_versions_pass(self):
        from agent.tools.erp.compat import check_service_api

        check_service_api()

    def test_mismatch_raises_a_clear_error(self):
        from agent.tools.erp import compat

        with mock.patch.object(compat, "available_service_api", return_value=2):
            with self.assertRaisesMessage(ImproperlyConfigured, "requires service API 1"):
                compat.check_service_api()

    def test_ready_runs_the_check(self):
        config = apps.get_app_config("agent")
        with mock.patch("agent.tools.erp.compat.check_service_api") as check:
            config.ready()
        check.assert_called_once_with()


class ConfTests(SimpleTestCase):
    def test_defaults_from_the_spec(self):
        limits = agent_conf.LIMITS
        self.assertEqual(limits["max_steps"], 40)
        self.assertEqual(limits["max_run_seconds"], 900)
        self.assertEqual(limits["max_tool_result_chars"], 20_000)
        self.assertEqual(limits["max_concurrent_runs"], 2)
        self.assertEqual(limits["model_timeout_s"], 120)
        self.assertEqual(agent_conf.EVENT_RETENTION_DAYS, 7)
        self.assertEqual(agent_conf.EXECUTOR_WORKERS, 2)
        self.assertFalse(agent_conf.RUN_INLINE)
        memory = agent_conf.MEMORY
        self.assertEqual(memory["title_max_chars"], 120)
        self.assertEqual(memory["content_max_chars"], 2_000)
        self.assertEqual(memory["prompt_pinned_chars"], 4_000)
        self.assertEqual(memory["prompt_index_titles"], 50)
        self.assertEqual(memory["search_limit"], 8)

    @override_settings(AGENT={"LIMITS": {"max_steps": 5}, "RUN_INLINE": True})
    def test_overrides_merge_one_level_deep(self):
        self.assertEqual(agent_conf.LIMITS["max_steps"], 5)
        self.assertEqual(agent_conf.LIMITS["max_run_seconds"], 900)
        self.assertTrue(agent_conf.RUN_INLINE)

    @override_settings(AGENT={"LIMITS": {"max_steps": 5}})
    def test_overrides_do_not_leak_into_defaults(self):
        agent_conf.LIMITS["max_steps"] = 99
        self.assertEqual(DEFAULTS["LIMITS"]["max_steps"], 40)
        self.assertEqual(agent_conf.LIMITS["max_steps"], 5)

    def test_unknown_names_raise(self):
        with self.assertRaises(AttributeError):
            agent_conf.NOT_A_SETTING

    @override_settings(AGENT={"NOT_A_SETTING": 1})
    def test_unknown_override_keys_are_rejected(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "NOT_A_SETTING"):
            agent_conf.LIMITS
