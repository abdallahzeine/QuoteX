"""The openai_compatible adapter against recorded Chat Completions traffic (SPEC 6.4, 6.5).

A real ChatOpenAI and openai client run over an httpx.MockTransport, so the SSE parsing,
chunk merging and request building under test are the libraries' own.
"""

import json
from pathlib import Path

import httpx
from django.test import SimpleTestCase

from agent.llm.base import ConnectionConfig, ProviderError, ProviderErrorKind
from agent.llm.openai_compat import OpenAICompatibleProvider
from agent.llm.types import (Completed, Message, ModelRequest, OpaqueBlock, StopReason,
                             SystemPart, TextBlock, TextDelta, ToolResultBlock, ToolSpec,
                             ToolUseBlock, ToolUseStarted, Usage)

FIXTURES = Path(__file__).parent / "fixtures" / "openai"
TAX_LIST = ToolSpec("tax_list", "List tax profiles.", {
    "type": "object", "properties": {"page": {"type": "integer"}}, "additionalProperties": False})


def sse(name):
    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                          content=(FIXTURES / name).read_bytes())


def error(status, name):
    return httpx.Response(status, json=json.loads((FIXTURES / name).read_text()))


class Recorder:
    """An httpx MockTransport handler that replays responses and keeps the requests."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def body(self, index=0):
        return json.loads(self.requests[index].content)


def provider(recorder, **config):
    values = dict(kind="openai_compatible", base_url="https://llm.test/v1", api_key="sk-test",
                  default_model="fixture-model", timeout_s=30)
    values.update(config)
    client = httpx.Client(transport=httpx.MockTransport(recorder))
    return OpenAICompatibleProvider(ConnectionConfig(**values), http_client=client)


def simple_request(**overrides):
    values = dict(model="fixture-model", system=[SystemPart("Be brief.")],
                  messages=[Message("user", [TextBlock("Hi")])])
    values.update(overrides)
    return ModelRequest(**values)


class RequestTranslationTests(SimpleTestCase):
    def test_history_tools_and_parameters_reach_the_wire(self):
        recorder = Recorder(sse("text_stream.sse"))
        request = ModelRequest(
            model="chosen-model",
            system=[SystemPart("Base rules."), SystemPart(""), SystemPart("Now: Monday", False)],
            messages=[
                Message("user", [TextBlock("List taxes")]),
                Message("assistant", [
                    OpaqueBlock("other", {"thinking": "x"}), TextBlock("Checking."),
                    ToolUseBlock("call_1", "tax_list", {"page": 2}),
                    ToolUseBlock("call_2", "tax_list", {}, invalid_arguments='{"page": '),
                ]),
                Message("user", [ToolResultBlock("call_1", '{"count": 0}'),
                                 ToolResultBlock("call_2", "Arguments are not valid JSON.",
                                                 is_error=True)]),
                Message("user", [TextBlock("Thanks")]),
            ],
            tools=[TAX_LIST], max_output_tokens=256,
            params={"temperature": 0.2, "extra": {"top_k": 5}},
        )
        list(provider(recorder, extra={"ttl": 300, "top_k": 1}).stream(request))
        body = recorder.body()
        self.assertEqual(str(recorder.requests[0].url), "https://llm.test/v1/chat/completions")
        self.assertEqual(recorder.requests[0].headers["authorization"], "Bearer sk-test")
        self.assertEqual(body["model"], "chosen-model")
        self.assertTrue(body["stream"])
        self.assertEqual(body["stream_options"], {"include_usage": True})
        self.assertEqual(body["max_completion_tokens"], 256)
        self.assertEqual(body["temperature"], 0.2)
        self.assertEqual((body["ttl"], body["top_k"]), (300, 5))
        self.assertEqual(body["tools"], [{"type": "function", "function": {
            "name": "tax_list", "description": "List tax profiles.",
            "parameters": dict(TAX_LIST.input_schema)}}])
        self.assertEqual(body["messages"], [
            {"role": "system", "content": "Base rules.\n\nNow: Monday"},
            {"role": "user", "content": "List taxes"},
            {"role": "assistant", "content": "Checking.", "tool_calls": [
                {"type": "function", "id": "call_1",
                 "function": {"name": "tax_list", "arguments": '{"page": 2}'}},
                {"type": "function", "id": "call_2",
                 "function": {"name": "tax_list", "arguments": "{}"}},
            ]},
            {"role": "tool", "tool_call_id": "call_1", "content": '{"count": 0}'},
            {"role": "tool", "tool_call_id": "call_2",
             "content": "Error: Arguments are not valid JSON."},
            {"role": "user", "content": "Thanks"},
        ])

    def test_defaults_come_from_the_connection(self):
        recorder = Recorder(sse("text_stream.sse"))
        config = dict(max_output_tokens=99, temperature=0.7, api_key="")
        list(provider(recorder, **config).stream(simple_request(model="")))
        body = recorder.body()
        self.assertEqual(body["model"], "fixture-model")
        self.assertEqual(body["max_completion_tokens"], 99)
        self.assertEqual(body["temperature"], 0.7)
        self.assertNotIn("tools", body)
        self.assertEqual(recorder.requests[0].headers["authorization"], "Bearer not-needed")

    def test_invalid_arguments_are_replayed_as_an_empty_object_in_block_order(self):
        # Some local servers parse earlier tool-call arguments as JSON and reject the whole
        # request; the raw text reaches the model through the error tool result instead.
        recorder = Recorder(sse("text_stream.sse"))
        messages = [Message("user", [TextBlock("go")]),
                    Message("assistant", [
                        ToolUseBlock("bad", "tax_list", {}, invalid_arguments="{'page': 1"),
                        ToolUseBlock("ok", "tax_list", {"page": 1})]),
                    Message("user", [ToolResultBlock("bad", "Not JSON: {'page': 1", True),
                                     ToolResultBlock("ok", "[]")])]
        list(provider(recorder).stream(simple_request(messages=messages)))
        sent = recorder.body()["messages"]
        self.assertEqual([(call["id"], call["function"]["arguments"])
                          for call in sent[2]["tool_calls"]],
                         [("bad", "{}"), ("ok", '{"page": 1}')])
        for call in sent[2]["tool_calls"]:
            json.loads(call["function"]["arguments"])
        self.assertEqual(sent[3], {"role": "tool", "tool_call_id": "bad",
                                   "content": "Error: Not JSON: {'page': 1"})

    def test_tool_results_go_before_the_text_of_the_same_user_message(self):
        # Chat Completions needs every tool message right after the assistant's tool calls.
        recorder = Recorder(sse("text_stream.sse"))
        messages = [Message("user", [TextBlock("go")]),
                    Message("assistant", [ToolUseBlock("c1", "tax_list", {}),
                                          ToolUseBlock("c2", "tax_list", {"page": 2})]),
                    Message("user", [TextBlock("Also check VAT."), ToolResultBlock("c1", "[]"),
                                     TextBlock(" Thanks."), ToolResultBlock("c2", "[1]")])]
        list(provider(recorder).stream(simple_request(messages=messages)))
        sent = recorder.body()["messages"][3:]
        self.assertEqual([message["role"] for message in sent], ["tool", "tool", "user"])
        self.assertEqual([message.get("tool_call_id") for message in sent[:2]], ["c1", "c2"])
        self.assertEqual(sent[2]["content"], "Also check VAT. Thanks.")

    def test_the_request_timeout_reaches_the_http_client(self):
        recorder = Recorder(sse("text_stream.sse"), httpx.Response(200, json=json.loads(
            (FIXTURES / "models.json").read_text())))
        adapter = provider(recorder, timeout_s=42)
        list(adapter.stream(simple_request()))
        adapter.list_models()
        for request in recorder.requests:
            self.assertEqual(request.extensions["timeout"],
                             {"connect": 42, "read": 42, "write": 42, "pool": 42})

    def test_assistant_tool_call_without_text_sends_null_content(self):
        recorder = Recorder(sse("text_stream.sse"))
        messages = [Message("user", [TextBlock("go")]),
                    Message("assistant", [ToolUseBlock("c", "tax_list", {})]),
                    Message("user", [ToolResultBlock("c", "[]")])]
        list(provider(recorder).stream(simple_request(messages=messages)))
        self.assertIsNone(recorder.body()["messages"][2]["content"])


class ResponseTranslationTests(SimpleTestCase):
    def events(self, name):
        return list(provider(Recorder(sse(name))).stream(simple_request(tools=[TAX_LIST])))

    def test_text_stream(self):
        self.assertEqual(self.events("text_stream.sse"), [
            TextDelta("Hello"), TextDelta(" there."),
            Completed(Message("assistant", [TextBlock("Hello there.")]), StopReason.END,
                      Usage(12, 3, 4, 0)),
        ])

    def test_parallel_tool_calls(self):
        events = self.events("tool_stream.sse")
        self.assertEqual(events[:2], [ToolUseStarted("call_tax1", "tax_list"),
                                      ToolUseStarted("call_tax2", "tax_create")])
        self.assertEqual(events[2:], [Completed(
            Message("assistant", [ToolUseBlock("call_tax1", "tax_list", {"page": 2}),
                                  ToolUseBlock("call_tax2", "tax_create",
                                               {"name": "VAT", "rate": "0.15"})]),
            StopReason.TOOL_USE, Usage(40, 25))])

    def test_text_then_tool_call(self):
        events = self.events("text_then_tool_stream.sse")
        self.assertEqual(events[:2], [TextDelta("Let me look."), ToolUseStarted("call_t", "tax_list")])
        self.assertEqual(events[2].message.content,
                         (TextBlock("Let me look."), ToolUseBlock("call_t", "tax_list", {})))

    def test_unparseable_arguments_become_invalid_tool_uses(self):
        completed = self.events("invalid_tool_stream.sse")[-1]
        self.assertEqual(completed.message.content, (
            ToolUseBlock("call_bad", "tax_list", {}, invalid_arguments='{"page": '),
            ToolUseBlock("call_list", "tax_list", {}, invalid_arguments="[1, 2]"),
            ToolUseBlock("call_ok", "tax_list", {"page": 1}),
        ))
        self.assertEqual(completed.stop_reason, StopReason.TOOL_USE)
        self.assertEqual(completed.usage, Usage())

    def test_missing_and_duplicate_tool_call_ids_are_made_unique(self):
        # Some servers send no id, or the same id for every call of a message.
        def chunk(index, call_id, args):
            call = {"index": index, "type": "function",
                    "function": {"name": "tax_list", "arguments": args}}
            if call_id is not None:
                call["id"] = call_id
            return ('data: {"id":"x","object":"chat.completion.chunk","created":1,"model":"m",'
                    '"choices":[{"index":0,"delta":{"tool_calls":[%s]},"finish_reason":null}]}'
                    '\n\n' % json.dumps(call))
        body = (chunk(0, "call_0", "{}") + chunk(1, "call_0", '{"page": 2}')
                + chunk(2, None, '{"page": 3}') + chunk(3, "", "{}")
                + 'data: {"id":"x","object":"chat.completion.chunk","created":1,"model":"m",'
                  '"choices":[{"index":0,"delta":{},"finish_reason":"tool_calls"}]}\n\n'
                + "data: [DONE]\n\n")
        recorder = Recorder(httpx.Response(200, headers={"content-type": "text/event-stream"},
                                           content=body.encode()))
        events = list(provider(recorder).stream(simple_request(tools=[TAX_LIST])))
        uses = events[-1].message.content
        ids = [use.id for use in uses]
        self.assertEqual(ids[0], "call_0")
        self.assertEqual(len(set(ids)), 4)
        self.assertTrue(all(ids))
        self.assertEqual([use.input for use in uses], [{}, {"page": 2}, {"page": 3}, {}])
        started = [event.id for event in events if isinstance(event, ToolUseStarted)]
        self.assertEqual(started, ids)

    def test_empty_arguments_are_an_empty_object(self):
        completed = self.events("empty_args_tool_stream.sse")[-1]
        self.assertEqual(completed.message.content, (ToolUseBlock("call_e", "tax_list", {}),))

    def test_recorded_openrouter_text_stream(self):
        # Recorded from OpenRouter (2026-11-11); reasoning deltas after the third trimmed.
        # Reasoning is not content, and usage arrives on the finishing chunk.
        events = self.events("openrouter_text_stream.sse")
        text = "".join(event.text for event in events if isinstance(event, TextDelta))
        self.assertEqual(text, "Hello! How may I assist?")
        self.assertEqual(events[-1].message.content, (TextBlock(text),))
        self.assertEqual(events[-1].stop_reason, StopReason.END)
        self.assertEqual(events[-1].usage, Usage(16, 655, 0, 0))

    def test_recorded_openrouter_tool_stream(self):
        events = self.events("openrouter_tool_stream.sse")
        self.assertEqual(events[0], ToolUseStarted("call_3b14bb4a71b94828b13ce9d8", "tax_list"))
        self.assertEqual(events[-1].message.content, (
            ToolUseBlock("call_3b14bb4a71b94828b13ce9d8", "tax_list", {"search": "VAT"}),))
        self.assertEqual(events[-1].stop_reason, StopReason.TOOL_USE)
        self.assertEqual(events[-1].usage, Usage(119, 345, 0, 0))

    def test_stop_reasons_are_normalised(self):
        cases = {"stop_with_tools_stream.sse": StopReason.TOOL_USE,
                 "length_stream.sse": StopReason.MAX_TOKENS,
                 "content_filter_stream.sse": StopReason.REFUSED,
                 "text_stream.sse": StopReason.END}
        for name, reason in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.events(name)[-1].stop_reason, reason)


class ErrorMappingTests(SimpleTestCase):
    CASES = (
        (error(401, "error_401.json"), ProviderErrorKind.AUTH, False),
        (error(403, "error_401.json"), ProviderErrorKind.AUTH, False),
        (error(404, "error_404_model.json"), ProviderErrorKind.BAD_REQUEST, False),
        (error(429, "error_429.json"), ProviderErrorKind.RATE_LIMIT, True),
        (error(500, "error_500.json"), ProviderErrorKind.UNAVAILABLE, True),
        (error(503, "error_500.json"), ProviderErrorKind.UNAVAILABLE, True),
        (error(400, "error_400_context.json"), ProviderErrorKind.CONTEXT_TOO_LONG, False),
        (error(400, "error_400_local_context.json"), ProviderErrorKind.CONTEXT_TOO_LONG, False),
        (error(400, "error_400_tools.json"), ProviderErrorKind.BAD_REQUEST, False),
        (httpx.ConnectError("refused"), ProviderErrorKind.UNAVAILABLE, True),
        (httpx.ReadTimeout("slow"), ProviderErrorKind.UNAVAILABLE, True),
    )

    def test_provider_failures_map_to_error_kinds_without_retrying(self):
        for response, kind, retryable in self.CASES:
            with self.subTest(response=response, kind=kind):
                recorder = Recorder(response)
                with self.assertRaises(ProviderError) as caught:
                    list(provider(recorder).stream(simple_request()))
                self.assertEqual(caught.exception.kind, kind)
                self.assertEqual(caught.exception.retryable, retryable)
                self.assertTrue(caught.exception.message)
                self.assertEqual(len(recorder.requests), 1)

    def test_messages_carry_the_server_text(self):
        recorder = Recorder(error(404, "error_404_model.json"))
        with self.assertRaises(ProviderError) as caught:
            list(provider(recorder).stream(simple_request()))
        self.assertIn("404", caught.exception.message)
        self.assertIn("no-such-model", caught.exception.message)

    def test_an_error_sent_inside_the_stream(self):
        body = 'data: {"error": {"message": "upstream overloaded", "code": 502}}\n\n'
        recorder = Recorder(httpx.Response(200, headers={"content-type": "text/event-stream"},
                                           content=body.encode()))
        with self.assertRaises(ProviderError) as caught:
            list(provider(recorder).stream(simple_request()))
        self.assertEqual(caught.exception.kind, ProviderErrorKind.UNAVAILABLE)
        self.assertIn("upstream overloaded", caught.exception.message)


class ModelsAndCheckTests(SimpleTestCase):
    def test_list_models(self):
        recorder = Recorder(httpx.Response(200, json=json.loads(
            (FIXTURES / "models.json").read_text())))
        models = provider(recorder).list_models()
        self.assertEqual([model.id for model in models], ["another-model", "fixture-model"])
        self.assertEqual(str(recorder.requests[0].url), "https://llm.test/v1/models")

    def test_list_models_maps_errors(self):
        with self.assertRaises(ProviderError) as caught:
            provider(Recorder(error(401, "error_401.json"))).list_models()
        self.assertEqual(caught.exception.kind, ProviderErrorKind.AUTH)

    def test_check_with_tool_support(self):
        recorder = Recorder(sse("text_then_tool_stream.sse"))
        result = provider(recorder).check()
        self.assertTrue(result.ok)
        self.assertTrue(result.supports_tools)
        self.assertEqual(result.model, "fixture-model")
        self.assertIsInstance(result.latency_ms, int)
        self.assertEqual(recorder.body()["tools"][0]["function"]["name"], "connection_ping")

    def test_check_when_the_model_ignores_the_tool(self):
        result = provider(Recorder(sse("text_stream.sse"))).check()
        self.assertTrue(result.ok)
        self.assertFalse(result.supports_tools)

    def test_check_when_the_server_rejects_tools(self):
        recorder = Recorder(error(400, "error_400_tools.json"), sse("text_stream.sse"))
        result = provider(recorder).check()
        self.assertTrue(result.ok)
        self.assertFalse(result.supports_tools)
        self.assertIn("does not support tools", result.message)
        self.assertNotIn("tools", recorder.body(1))

    def test_check_reports_failures(self):
        result = provider(Recorder(error(401, "error_401.json"))).check()
        self.assertFalse(result.ok)
        self.assertIsNone(result.supports_tools)
        self.assertIn("Incorrect API key", result.message)

    def test_check_needs_a_model(self):
        recorder = Recorder()
        result = provider(recorder, default_model="").check()
        self.assertFalse(result.ok)
        self.assertEqual(recorder.requests, [])
