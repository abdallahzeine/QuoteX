"""The test support other agent tests build on."""

import unittest

import jsonschema

from django.test import TestCase

from agent.llm import registry
from agent.llm.base import LLMProvider, ProviderError, ProviderErrorKind
from agent.llm.types import (Completed, Message, ModelRequest, StopReason, SystemPart,
                             TextBlock, TextDelta, ToolUseBlock, ToolUseStarted,
                             content_from_json)
from agent.security import crypto
from agent.tests.support import (FAKE_KIND, FakeProvider, ScriptExhausted, add_message,
                                 call_tool,
                                 install_fake_provider, make_connection, make_conversation,
                                 make_run, make_staff_user, make_user)


def request():
    return ModelRequest(model="fake-model", system=[SystemPart("s")],
                        messages=[Message("user", [TextBlock("hi")])])


class FactoryTests(TestCase):
    def test_users(self):
        self.assertFalse(make_user().is_staff)
        self.assertTrue(make_staff_user().is_staff)
        self.assertNotEqual(make_user().username, make_user().username)

    def test_connection_uses_the_fake_kind_and_encrypts_the_key(self):
        connection = make_connection(api_key="sk-x")
        self.assertEqual(connection.provider, FAKE_KIND)
        self.assertEqual(crypto.decrypt(connection.encrypted_api_key), "sk-x")

    def test_conversation_run_and_messages(self):
        conversation = make_conversation()
        self.assertEqual(conversation.model, "fake-model")
        run = make_run(conversation)
        self.assertEqual(run.status, "queued")
        add_message(conversation, "user", "hello")
        second = add_message(conversation, "assistant", [ToolUseBlock("c", "tax_list", {})])
        self.assertEqual(second.seq, 2)
        self.assertEqual(content_from_json(second.content), (ToolUseBlock("c", "tax_list", {}),))
        self.assertIsNone(make_conversation(connection=None).connection)


class FakeProviderTests(TestCase):
    def test_installed_through_the_registry(self):
        fake = install_fake_provider(self)
        connection = make_connection()
        self.assertIs(registry.build_provider(connection), fake)
        self.assertEqual(fake.configs[0].connection_id, connection.id)
        self.assertIsInstance(fake, LLMProvider)

    def test_scripted_turns_in_order(self):
        fake = FakeProvider()
        fake.reply("Hello there").call("tax_list", {"page": 2}, id="c1")
        fake.calls(("tax_get", {"tax_id": 1}), ("tax_list", {}), text="Two calls.")
        first = list(fake.stream(request()))
        self.assertEqual(first[:2], [TextDelta("Hello "), TextDelta("there")])
        self.assertEqual(first[-1].message, Message("assistant", [TextBlock("Hello there")]))
        self.assertEqual(first[-1].stop_reason, StopReason.END)
        second = list(fake.stream(request()))
        self.assertEqual(second, [ToolUseStarted("c1", "tax_list"), Completed(
            Message("assistant", [ToolUseBlock("c1", "tax_list", {"page": 2})]),
            StopReason.TOOL_USE, second[-1].usage)])
        third = list(fake.stream(request()))
        self.assertEqual(third[0], TextDelta("Two calls."))
        names = [block.name for block in third[-1].message.content[1:]]
        self.assertEqual(names, ["tax_get", "tax_list"])
        self.assertEqual(len(fake.requests), 3)
        fake.assert_exhausted()

    def test_failures(self):
        fake = FakeProvider().fail("rate_limit").reply_then_fail(["a", "b"], "unavailable")
        with self.assertRaises(ProviderError) as caught:
            list(fake.stream(request()))
        self.assertEqual(caught.exception.kind, ProviderErrorKind.RATE_LIMIT)
        received = []
        with self.assertRaises(ProviderError):
            for event in fake.stream(request()):
                received.append(event)
        self.assertEqual(received, [TextDelta("a"), TextDelta("b")])

    def test_hook_runs_before_each_event(self):
        seen = []
        fake = FakeProvider().reply(["a", "b"], before_event=lambda i, e: seen.append(i))
        list(fake.stream(request()))
        self.assertEqual(seen, [0, 1, 2])

    def test_running_out_of_turns_and_unused_turns_fail_loudly(self):
        fake = FakeProvider()
        with self.assertRaises(ScriptExhausted):
            list(fake.stream(request()))
        with self.assertRaises(AssertionError):
            fake.assert_exhausted()
        with self.assertRaises(AssertionError):
            FakeProvider().reply("x").assert_exhausted()

    def test_running_out_of_turns_escapes_a_broad_except(self):
        # A loop's catch-all must not turn a script error into a "failed run" that a test
        # then accepts.
        fake = FakeProvider()
        with self.assertRaises(ScriptExhausted):
            try:
                list(fake.stream(request()))
            except Exception:
                self.fail("ScriptExhausted was caught by except Exception")

    def test_a_swallowed_overrun_still_fails_the_test(self):
        class Inner(unittest.TestCase):
            def test_swallows(self):
                fake = install_fake_provider(self)
                try:
                    list(fake.stream(request()))
                except BaseException:
                    pass

        result = unittest.TestResult()
        Inner("test_swallows").run(result)
        self.assertEqual(len(result.errors) + len(result.failures), 1, result.errors)
        self.assertIn("no scripted turn left", str(result.errors + result.failures))


class CallToolTests(TestCase):
    def test_arguments_are_validated_with_format_checking_like_the_dispatcher(self):
        args = {"customer_id": 1, "title": "Call back", "due_date": "31/12/2026"}
        with self.assertRaises(jsonschema.ValidationError) as caught:
            call_tool("customer_action_create", args)
        self.assertEqual(caught.exception.validator, "format")
        with self.assertRaises(jsonschema.ValidationError):
            call_tool("tax_list", {"page": 0})
