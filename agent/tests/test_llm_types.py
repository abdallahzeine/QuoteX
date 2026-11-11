"""Canonical message format and its JSON form in Message.content (SPEC 6.3)."""

import json
from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from agent.llm.types import (
    Completed,
    Message,
    ModelRequest,
    OpaqueBlock,
    StopReason,
    SystemPart,
    TextBlock,
    TextDelta,
    ToolResultBlock,
    ToolSpec,
    ToolUseBlock,
    ToolUseStarted,
    Usage,
    block_from_json,
    block_to_json,
    content_from_json,
    content_to_json,
    message_from_json,
    message_to_json,
    text_of,
    tool_uses,
)


class BlockJsonTests(SimpleTestCase):
    def test_every_block_round_trips_through_json(self):
        blocks = [
            TextBlock("Hello"),
            ToolUseBlock("call_1", "tax_list", {"page": 2}),
            ToolUseBlock("call_2", "tax_get", {}, invalid_arguments='{"tax_id": '),
            ToolResultBlock("call_1", "[]", is_error=False),
            ToolResultBlock("call_2", "bad arguments", is_error=True),
            OpaqueBlock("openai_compatible", {"reasoning": "..."}),
        ]
        for block in blocks:
            with self.subTest(block=block):
                stored = json.loads(json.dumps(block_to_json(block)))
                self.assertEqual(block_from_json(stored), block)

    def test_json_shapes_are_stable(self):
        self.assertEqual(block_to_json(TextBlock("hi")), {"type": "text", "text": "hi"})
        self.assertEqual(
            block_to_json(ToolUseBlock("c", "tax_list", {"page": 1})),
            {"type": "tool_use", "id": "c", "name": "tax_list", "input": {"page": 1}},
        )
        self.assertEqual(
            block_to_json(ToolResultBlock("c", "ok")),
            {"type": "tool_result", "tool_use_id": "c", "content": "ok", "is_error": False},
        )
        self.assertEqual(
            block_to_json(OpaqueBlock("p", {"x": 1})),
            {"type": "opaque", "provider": "p", "data": {"x": 1}},
        )

    def test_invalid_arguments_are_kept_only_when_present(self):
        stored = block_to_json(ToolUseBlock("c", "n", {}, invalid_arguments="{oops"))
        self.assertEqual(stored["invalid_arguments"], "{oops")
        self.assertNotIn("invalid_arguments", block_to_json(ToolUseBlock("c", "n", {})))

    def test_unknown_and_reserved_types_are_rejected(self):
        for raw in ({"type": "attachment"}, {"type": "image"}, {}, "text"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                block_from_json(raw)

    def test_content_list_round_trip(self):
        content = (TextBlock("a"), ToolUseBlock("c", "n", {"x": [1, 2]}))
        self.assertEqual(content_from_json(content_to_json(content)), content)

    def test_message_round_trip(self):
        message = Message("assistant", [TextBlock("a")])
        stored = message_to_json(message)
        self.assertEqual(stored, {"role": "assistant", "content": [{"type": "text", "text": "a"}]})
        self.assertEqual(message_from_json(stored), message)


class TypeTests(SimpleTestCase):
    def test_message_content_is_a_tuple_and_frozen(self):
        message = Message("user", [TextBlock("a")])
        self.assertIsInstance(message.content, tuple)
        with self.assertRaises(FrozenInstanceError):
            message.role = "assistant"

    def test_message_role_is_checked(self):
        with self.assertRaises(ValueError):
            Message("system", ())

    def test_helpers(self):
        message = Message(
            "assistant",
            (TextBlock("one "), ToolUseBlock("c1", "a", {}), TextBlock("two"),
             ToolUseBlock("c2", "b", {})),
        )
        self.assertEqual(text_of(message), "one two")
        self.assertEqual([block.id for block in tool_uses(message)], ["c1", "c2"])

    def test_usage_adds_and_round_trips(self):
        total = Usage(10, 2, 1, 0) + Usage(5, 3, 0, 4)
        self.assertEqual(total, Usage(15, 5, 1, 4))
        self.assertEqual(Usage.from_json(total.to_json()), total)
        self.assertEqual(Usage.from_json({}), Usage())
        self.assertEqual(
            Usage(1, 2).to_json(),
            {"input_tokens": 1, "output_tokens": 2, "cache_read_tokens": 0,
             "cache_write_tokens": 0},
        )

    def test_stop_reasons(self):
        self.assertEqual(
            {reason.value for reason in StopReason}, {"end", "tool_use", "max_tokens", "refused"}
        )

    def test_request_and_events(self):
        request = ModelRequest(
            model="m",
            system=[SystemPart("base", stable=True), SystemPart("now", stable=False)],
            messages=[Message("user", [TextBlock("hi")])],
            tools=[ToolSpec("tax_list", "List taxes.", {"type": "object"})],
            max_output_tokens=100,
        )
        self.assertIsInstance(request.system, tuple)
        self.assertIsInstance(request.messages, tuple)
        self.assertIsInstance(request.tools, tuple)
        self.assertEqual(dict(request.params), {})
        done = Completed(Message("assistant", [TextBlock("x")]), StopReason.END, Usage())
        self.assertEqual(done.stop_reason, "end")
        self.assertEqual(TextDelta("x").text, "x")
        self.assertEqual(ToolUseStarted("c", "n").name, "n")
