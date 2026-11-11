"""model_step.run: one model call, its events, the stored message, retries and
cancellation while streaming (SPEC 6.5, 7.2, 7.6).

``time.sleep`` is replaced so interruptible retry waits do not delay tests.
"""

from unittest import mock

from django.test import TestCase, override_settings

from agent.llm.base import ProviderError, ProviderErrorKind
from agent.llm.types import (Completed, Message, ModelRequest, StopReason, SystemPart,
                             TextBlock, ToolUseBlock, ToolUseStarted, Usage, content_from_json)
from agent.models import Run
from agent.models.choices import RunStatus
from agent.runtime import model_step
from agent.runtime.events import EventWriter
from agent.runtime.model_step import RunCancelled, StepResult
from agent.tests.support import (DEFAULT_USAGE, FakeProvider, add_message, event_rows,
                                 make_conversation, make_run)


def cancel_at(run, index):
    def hook(position, event):
        if position == index:
            Run.objects.filter(pk=run.pk).update(cancel_requested=True)
    return hook


class StepCase(TestCase):
    def setUp(self):
        self.conversation = make_conversation()
        add_message(self.conversation, "user", "Hello")
        self.run_row = make_run(self.conversation, status=RunStatus.RUNNING)
        self.fake = FakeProvider()
        self.request = ModelRequest(model="fake-model", system=[SystemPart("Be brief.")],
                                    messages=[Message("user", [TextBlock("Hello")])])
        sleep = mock.patch("time.sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def step(self):
        return model_step.run(self.run_row, self.request, provider=self.fake,
                              events=EventWriter(self.run_row.id))

    def stored(self):
        return list(self.conversation.messages.filter(role="assistant").order_by("seq"))

    def reloaded(self):
        return Run.objects.get(pk=self.run_row.pk)

    def text_of_events(self):
        return "".join(p["text"] for _, p in event_rows(self.run_row, "text.delta"))

    def types(self):
        """Event types with runs of text.delta collapsed, since coalescing may split
        them."""
        collapsed = []
        for kind, _ in event_rows(self.run_row):
            if not (kind == "text.delta" and collapsed and collapsed[-1] == kind):
                collapsed.append(kind)
        return collapsed


class CompletedStepTests(StepCase):
    def test_a_reply_is_streamed_stored_and_counted(self):
        self.fake.reply("Hello there")
        result = self.step()
        self.assertEqual(result, StepResult(Message("assistant", [TextBlock("Hello there")]),
                                            2, StopReason.END, DEFAULT_USAGE))
        [row] = self.stored()
        self.assertEqual((row.seq, row.usage), (2, DEFAULT_USAGE.to_json()))
        self.assertEqual(content_from_json(row.content), (TextBlock("Hello there"),))
        run = self.reloaded()
        self.assertEqual((run.steps, run.usage), (1, DEFAULT_USAGE.to_json()))
        self.assertEqual(self.types(), ["message.start", "text.delta", "message.end"])
        events = event_rows(self.run_row)
        self.assertEqual(events[0][1], {"seq": 2, "role": "assistant", "v": 1})
        self.assertEqual(events[-1][1], {"seq": 2, "usage": DEFAULT_USAGE.to_json(), "v": 1})
        self.assertEqual(self.text_of_events(), "Hello there")
        self.assertEqual(self.fake.requests, [self.request])
        self.fake.assert_exhausted()

    def test_usage_and_steps_add_to_the_run(self):
        Run.objects.filter(pk=self.run_row.pk).update(
            steps=3, usage=Usage(10, 5, 1, 2).to_json())
        self.run_row.refresh_from_db()
        self.fake.reply("ok", usage=Usage(100, 20, 7, 0))
        self.step()
        run = self.reloaded()
        self.assertEqual(run.steps, 4)
        self.assertEqual(run.usage, Usage(110, 25, 8, 2).to_json())

    def test_tool_uses_are_stored_and_the_stop_reason_is_returned(self):
        self.fake.call("tax_list", {"page": 1}, id="call_9", text="Checking.")
        result = self.step()
        self.assertEqual(result.stop_reason, StopReason.TOOL_USE)
        blocks = content_from_json(self.stored()[0].content)
        self.assertEqual(blocks, (TextBlock("Checking."),
                                  ToolUseBlock("call_9", "tax_list", {"page": 1})))
        self.fake.assert_exhausted()

    def test_max_tokens_is_returned_as_it_is(self):
        self.fake.reply("Cut sho", stop=StopReason.MAX_TOKENS)
        self.assertEqual(self.step().stop_reason, StopReason.MAX_TOKENS)
        self.assertEqual(len(self.stored()), 1)


class RetryTests(StepCase):
    def test_a_retryable_error_is_retried_after_the_backoff(self):
        self.fake.fail("rate_limit", "Slow down.").reply("Done.")
        result = self.step()
        self.assertEqual(result.message, Message("assistant", [TextBlock("Done.")]))
        self.assertAlmostEqual(sum(c.args[0] for c in self.sleep.call_args_list), 2)
        self.assertTrue(all(c.args[0] <= .1 for c in self.sleep.call_args_list))
        self.assertEqual(self.types(), ["message.start", "run.error", "message.start",
                                        "text.delta", "message.end"])
        starts = [p["seq"] for _, p in event_rows(self.run_row, "message.start")]
        self.assertEqual(starts, [2, 2])
        self.assertEqual(event_rows(self.run_row, "run.error"),
                         [("run.error", {"message": "Slow down.", "retryable": True, "v": 1})])
        self.assertEqual(self.reloaded().steps, 1)  # retries are not steps
        self.assertEqual(len(self.stored()), 1)
        self.fake.assert_exhausted()

    def test_a_partial_attempt_is_discarded(self):
        self.fake.reply_then_fail(["par", "tial"], "unavailable").reply("Full answer")
        self.step()
        [row] = self.stored()
        self.assertEqual(content_from_json(row.content), (TextBlock("Full answer"),))
        kinds = self.types()
        self.assertEqual(kinds, ["message.start", "text.delta", "run.error", "message.start",
                                 "text.delta", "message.end"])
        self.assertEqual(self.text_of_events(), "partialFull answer")

    def test_the_third_failure_propagates(self):
        self.fake.fail("rate_limit").fail("unavailable").fail("rate_limit", "Still busy.")
        with self.assertRaises(ProviderError) as caught:
            self.step()
        self.assertEqual((caught.exception.kind, caught.exception.message),
                         (ProviderErrorKind.RATE_LIMIT, "Still busy."))
        self.assertAlmostEqual(sum(c.args[0] for c in self.sleep.call_args_list), 8)
        self.assertEqual(len(event_rows(self.run_row, "run.error")), 2)
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.reloaded().steps, 1)
        self.fake.assert_exhausted()

    @override_settings(AGENT={"RETRY_BACKOFF_S": (0.5, 0.25)})
    def test_backoff_comes_from_the_settings(self):
        self.fake.fail("rate_limit").fail("rate_limit").reply("ok")
        self.step()
        self.assertAlmostEqual(sum(c.args[0] for c in self.sleep.call_args_list), .75)

    def test_the_error_flag_decides_what_is_retried(self):
        self.fake.fail("bad_request", "Try again.", retryable=True).reply("ok")
        self.step()
        self.assertAlmostEqual(sum(c.args[0] for c in self.sleep.call_args_list), 2)
        self.fake.assert_exhausted()

    def test_other_errors_propagate_at_once(self):
        for kind in ("auth", "bad_request", "context_too_long"):
            self.fake.fail(kind, "No.")
            with self.assertRaises(ProviderError) as caught:
                self.step()
            self.assertEqual(caught.exception.kind, ProviderErrorKind(kind), kind)
        self.assertEqual(self.sleep.call_count, 0)
        self.assertEqual(event_rows(self.run_row, "run.error"), [])
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.reloaded().steps, 3)
        self.fake.assert_exhausted()


class CancelTests(StepCase):
    def test_text_streamed_before_a_cancel_is_kept(self):
        self.fake.reply(["One ", "two ", "three"], before_event=cancel_at(self.run_row, 1))
        with self.assertRaises(RunCancelled):
            self.step()
        [row] = self.stored()
        [block] = content_from_json(row.content)
        self.assertIsInstance(block, TextBlock)
        self.assertTrue(block.text)
        self.assertTrue("One two three".startswith(block.text))
        self.assertNotEqual(block.text, "One two three")
        self.assertEqual(block.text, self.text_of_events())
        self.assertEqual(Usage.from_json(row.usage), Usage())
        self.assertEqual(self.types()[-1], "message.end")
        self.assertEqual(event_rows(self.run_row, "message.end")[0][1]["seq"], row.seq)

    def test_a_cancel_before_any_text_stores_nothing(self):
        use = ToolUseBlock("c1", "tax_list", {})
        self.fake.script([ToolUseStarted("c1", "tax_list"),
                          Completed(Message("assistant", [use]), StopReason.TOOL_USE,
                                    DEFAULT_USAGE)],
                         before_event=cancel_at(self.run_row, 0))
        with self.assertRaises(RunCancelled):
            self.step()
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.types(), ["message.start"])
        self.assertEqual(self.reloaded().steps, 1)
