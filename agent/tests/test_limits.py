"""Step, time and size limits (SPEC 7.5): the effective values, active time, which limit a
run has breached, and how a tool result is cut."""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from agent.models import AgentSettings
from agent.runtime.limits import (STEP_LIMIT_MESSAGE, TIME_LIMIT_MESSAGE, Limits,
                                  active_seconds, breached_limit, effective_limits,
                                  truncate_result)
from agent.tests.support import make_run

DEFAULTS = Limits(max_steps=40, max_run_seconds=900, max_tool_result_chars=20_000,
                  max_concurrent_runs=2, model_timeout_s=120)


class EffectiveLimitsTests(TestCase):
    def test_module_defaults(self):
        self.assertEqual(effective_limits(), DEFAULTS)

    def test_workspace_settings_override_and_unknown_keys_are_ignored(self):
        settings = AgentSettings.load()
        settings.limits = {"max_steps": 5, "max_run_seconds": 60, "bogus": 1}
        settings.save()
        expected = Limits(5, 60, 20_000, 2, 120)
        self.assertEqual(effective_limits(), expected)  # loads the row itself
        self.assertEqual(effective_limits(settings), expected)

    def test_values_are_ints(self):
        settings = AgentSettings.load()
        settings.limits = {"max_steps": "12", "max_tool_result_chars": 500.0}
        limits = effective_limits(settings)
        self.assertEqual((limits.max_steps, limits.max_tool_result_chars), (12, 500))
        self.assertIsInstance(limits.max_steps, int)
        self.assertIsInstance(limits.max_tool_result_chars, int)

    @override_settings(AGENT={"LIMITS": {"max_steps": 7}})
    def test_module_settings_are_the_base_the_workspace_overrides(self):
        settings = AgentSettings.load()
        self.assertEqual(effective_limits(settings).max_steps, 7)
        self.assertEqual(effective_limits(settings).max_run_seconds, 900)
        settings.limits = {"max_steps": 3}
        self.assertEqual(effective_limits(settings).max_steps, 3)


class ActiveSecondsTests(TestCase):
    def test_counts_stored_time_plus_the_current_stretch(self):
        now = timezone.now()
        paused = make_run(active_seconds=12.5, active_since=None)
        self.assertEqual(active_seconds(paused, now=now), 12.5)
        running = make_run(active_seconds=10, active_since=now - timedelta(seconds=30))
        self.assertAlmostEqual(active_seconds(running, now=now), 40.0, places=3)

    def test_defaults_to_the_current_time(self):
        run = make_run(active_seconds=0, active_since=timezone.now() - timedelta(seconds=5))
        self.assertGreaterEqual(active_seconds(run), 5.0)
        self.assertLess(active_seconds(run), 60.0)


class BreachedLimitTests(TestCase):
    limits = Limits(max_steps=3, max_run_seconds=100, max_tool_result_chars=1_000,
                    max_concurrent_runs=2, model_timeout_s=10)

    def test_steps(self):
        now = timezone.now()
        self.assertIsNone(breached_limit(make_run(steps=2), self.limits, now=now))
        self.assertEqual(breached_limit(make_run(steps=3), self.limits, now=now),
                         STEP_LIMIT_MESSAGE)
        self.assertEqual(STEP_LIMIT_MESSAGE, "step limit reached")

    def test_active_time(self):
        now = timezone.now()
        at_limit = make_run(active_seconds=100)
        self.assertIsNone(breached_limit(at_limit, self.limits, now=now))
        stored = make_run(active_seconds=100.5)
        self.assertEqual(breached_limit(stored, self.limits, now=now), TIME_LIMIT_MESSAGE)
        stretch = make_run(active_seconds=80, active_since=now - timedelta(seconds=30))
        self.assertEqual(breached_limit(stretch, self.limits, now=now), TIME_LIMIT_MESSAGE)

    def test_waiting_time_does_not_count(self):
        # Started an hour ago, but only 20 s of it were spent running.
        now = timezone.now()
        run = make_run(started_at=now - timedelta(hours=1), active_seconds=20,
                       active_since=None)
        self.assertIsNone(breached_limit(run, self.limits, now=now))


class TruncateResultTests(TestCase):
    def test_text_that_fits_is_unchanged(self):
        self.assertEqual(truncate_result("abc", 3), "abc")
        self.assertEqual(truncate_result("", 3), "")

    def test_long_text_is_cut_with_a_note(self):
        text = "".join(chr(ord("a") + index % 26) for index in range(5_000))
        cut = truncate_result(text, 1_000)
        self.assertTrue(cut.startswith(text[:1_000]))
        self.assertFalse(cut.startswith(text[:1_001]))
        note = cut[1_000:]
        self.assertIn("5000", note.replace(",", ""))  # the original length
        self.assertLess(len(cut), 1_500)
        self.assertTrue(note.strip())
