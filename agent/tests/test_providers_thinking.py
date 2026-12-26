"""Model metadata, thinking levels and the Anthropic-compatible and Google adapters.

Deterministic: no request leaves the process.
"""
import json
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet
from django.test import SimpleTestCase, TestCase, override_settings
from langchain_core.messages import AIMessage, AIMessageChunk
from rest_framework.test import APIClient

from agent.llm import anthropic_compat, google_genai, openai_compat
from agent.llm.base import ConnectionConfig, ProviderError, ProviderErrorKind
from agent.llm.chat_base import as_provider_error
from agent.llm.langchain_bridge import to_langchain, translate_stream
from agent.llm.types import (Message, ModelRequest, OpaqueBlock, SystemPart, TextBlock,
                             ToolResultBlock, ToolUseBlock, content_from_json, content_to_json)
from agent.models import LLMConnection
from agent.runtime.context import thinking_params
from agent.tests.support import make_connection, make_conversation, make_user


def config(kind="openai_compatible", base_url="https://openrouter.ai/api/v1", **extra):
    return ConnectionConfig(kind=kind, base_url=base_url, api_key="key", default_model="m",
                            max_output_tokens=1024, **extra)


def request(**params):
    return ModelRequest(model="m", system=[SystemPart("s")],
                        messages=[Message("user", [TextBlock("hi")])], params=params)


class OpenAIMetadataTests(SimpleTestCase):
    def test_openrouter_row_keeps_limits_tools_and_reasoning(self):
        info = openai_compat._model_info({
            "id": "deepseek/r1", "name": "R1", "context_length": 64000,
            "top_provider": {"max_completion_tokens": 8000},
            "supported_parameters": ["tools", "reasoning"]}, {})
        self.assertEqual((info.label, info.context_window, info.max_output_tokens),
                         ("R1", 64000, 8000))
        self.assertTrue(info.supports_tools)
        self.assertEqual(info.thinking, ["off", "low", "medium", "high"])

    def test_models_without_tools_or_for_embeddings_are_left_out(self):
        self.assertIsNone(openai_compat._model_info(
            {"id": "x", "supported_parameters": ["temperature"]}, {}))
        self.assertIsNone(openai_compat._model_info(
            {"id": "e"}, {"lm_studio": {"type": "embeddings"}}))
        self.assertIsNone(openai_compat._model_info({"id": "nomic-embed-text"}, {}))

    def test_lm_studio_and_ollama_metadata(self):
        studio = openai_compat._model_info({"id": "q"}, {"lm_studio": {
            "type": "llm", "max_context_length": 32768, "capabilities": ["tool_use"]}})
        self.assertEqual((studio.context_window, studio.supports_tools, studio.thinking),
                         (32768, True, []))
        ollama = openai_compat._model_info({"id": "qwen3"}, {"ollama": {
            "capabilities": ["completion", "tools", "thinking"],
            "model_info": {"qwen3.context_length": 40960}}})
        self.assertEqual(ollama.context_window, 40960)
        self.assertEqual(ollama.thinking, ["off", "low", "medium", "high"])

    def test_native_endpoints_are_asked_only_of_local_servers(self):
        self.assertEqual(openai_compat._server_root("http://localhost:1234/v1"),
                         "http://localhost:1234")
        self.assertEqual(openai_compat._server_root("http://192.168.1.5:11434/v1"),
                         "http://192.168.1.5:11434")
        self.assertEqual(openai_compat._server_root("https://api.openai.com/v1"), "")

    def test_thinking_level_reaches_the_request_body(self):
        self.assertEqual(openai_compat._thinking_body("high", "https://openrouter.ai/api/v1"),
                         {"reasoning": {"effort": "high"}})
        self.assertEqual(openai_compat._thinking_body("off", "https://openrouter.ai/api/v1"),
                         {"reasoning": {"enabled": False}})
        self.assertEqual(openai_compat._thinking_body("low", "http://localhost:11434/v1"),
                         {"reasoning_effort": "low"})
        self.assertEqual(openai_compat._thinking_body("", "http://localhost:11434/v1"), {})
        chat = openai_compat.OpenAICompatibleProvider(config())._chat(request(thinking="low"))
        self.assertEqual(chat.extra_body, {"reasoning": {"effort": "low"}})


ANTHROPIC_CAPS = {
    "thinking": {"supported": True, "types": {"adaptive": {"supported": True},
                                              "disabled": {"supported": True},
                                              "enabled": {"supported": False}}},
    "effort": {"supported": True, "low": {"supported": True}, "medium": {"supported": True},
               "high": {"supported": True}, "max": {"supported": True}},
}


class AnthropicTests(SimpleTestCase):
    def test_model_info_reads_the_capabilities(self):
        info = anthropic_compat._model_info({"id": "claude-x", "display_name": "Claude X",
                                             "max_input_tokens": 200000, "max_tokens": 64000,
                                             "capabilities": ANTHROPIC_CAPS})
        self.assertEqual((info.label, info.context_window, info.max_output_tokens),
                         ("Claude X", 200000, 64000))
        self.assertEqual(info.thinking, ["off", "low", "medium", "high"])
        self.assertEqual(info.details["thinking_style"], "adaptive")
        bare = anthropic_compat._model_info({"id": "compat-model"})
        self.assertEqual(bare.thinking, [])

    def test_thinking_options(self):
        self.assertEqual(anthropic_compat._thinking_options("", None), {})
        self.assertEqual(anthropic_compat._thinking_options("off", "adaptive"),
                         {"thinking": {"type": "disabled"}})
        self.assertEqual(anthropic_compat._thinking_options("high", "adaptive"),
                         {"thinking": {"type": "adaptive"}, "reasoning_effort": "high"})
        self.assertEqual(anthropic_compat._thinking_options("low", "budget"),
                         {"thinking": {"type": "enabled", "budget_tokens": 2048}})

    def test_budget_thinking_raises_max_tokens_and_drops_temperature(self):
        adapter = anthropic_compat.AnthropicCompatibleProvider(
            config("anthropic_compatible", "https://api.anthropic.com/v1", temperature=0.3))
        chat = adapter._chat(request(thinking="high", thinking_style="budget"))
        self.assertGreater(chat.max_tokens, 24576)
        self.assertIsNone(chat.temperature)
        self.assertEqual(chat.anthropic_api_url, "https://api.anthropic.com")
        plain = adapter._chat(request())
        self.assertEqual((plain.max_tokens, plain.temperature), (1024, 0.3))


class GoogleTests(SimpleTestCase):
    def test_model_info(self):
        flash = google_genai._model_info({"name": "models/gemini-2.5-flash", "thinking": True,
                                          "input_token_limit": 1048576,
                                          "output_token_limit": 65536})
        self.assertEqual(flash.id, "gemini-2.5-flash")
        self.assertEqual(flash.thinking, ["off", "low", "medium", "high"])
        self.assertEqual(google_genai._model_info(
            {"name": "models/gemini-2.5-pro", "thinking": True}).thinking,
            ["low", "medium", "high"])
        self.assertEqual(google_genai._model_info(
            {"name": "models/gemini-3-pro", "thinking": True}).thinking, ["low", "high"])

    def test_thinking_options(self):
        self.assertEqual(google_genai._thinking_options("off", "budget"), {"thinking_budget": 0})
        self.assertEqual(google_genai._thinking_options("medium", "budget"),
                         {"thinking_budget": 8192})
        self.assertEqual(google_genai._thinking_options("high", "level"),
                         {"thinking_level": "high"})

    def test_chat_model_builds(self):
        chat = google_genai.GoogleProvider(config("google", "")) \
            ._chat(request(thinking="off", thinking_style="budget"))
        self.assertEqual(chat.thinking_budget, 0)
        self.assertEqual(chat.max_output_tokens, 1024)


class BridgeReplayTests(SimpleTestCase):
    def test_thinking_blocks_are_kept_and_replayed_to_the_same_kind_only(self):
        chunks = [AIMessageChunk(content=[{"type": "thinking", "thinking": "hmm",
                                           "signature": "sig", "index": 0}]),
                  AIMessageChunk(content=[{"type": "text", "text": "Hi", "index": 1}],
                                 response_metadata={"stop_reason": "end_turn"})]
        message = list(translate_stream(chunks, {}, "anthropic_compatible"))[-1].message
        stored = content_from_json(json.loads(json.dumps(content_to_json(message.content))))
        self.assertIsInstance(stored[0], OpaqueBlock)
        history = ModelRequest(model="m", system=[], messages=[
            Message("user", [TextBlock("q")]), Message("assistant", stored)])
        replayed = to_langchain(history, "anthropic_compatible")[-1]
        self.assertEqual(replayed.content[0],
                         {"type": "thinking", "thinking": "hmm", "signature": "sig"})
        self.assertEqual(to_langchain(history, "google")[-1].content, "Hi")
        self.assertEqual(to_langchain(history)[-1].content, "Hi")

    def test_gemini_signatures_follow_the_tool_call(self):
        key = "__gemini_function_call_thought_signatures__"
        chunk = AIMessageChunk(content="", additional_kwargs={key: {"c1": "c2ln"}},
                               tool_call_chunks=[{"name": "tax_list", "args": "{}", "id": "c1",
                                                  "index": 0}])
        message = list(translate_stream([chunk], {}, "google"))[-1].message
        history = ModelRequest(model="m", system=[], messages=[
            Message("user", [TextBlock("q")]), message,
            Message("user", [ToolResultBlock("c1", "[]")])])
        assistant = [m for m in to_langchain(history, "google") if isinstance(m, AIMessage)][0]
        self.assertEqual(assistant.additional_kwargs[key], {"c1": "c2ln"})
        self.assertEqual(assistant.tool_calls[0]["id"], "c1")


class ErrorMappingTests(SimpleTestCase):
    def test_status_codes_anywhere_in_the_chain(self):
        class Upstream(Exception):
            code = 429

        try:
            try:
                raise Upstream("quota")
            except Upstream as inner:
                raise RuntimeError("wrapped") from inner
        except RuntimeError as error:
            mapped = as_provider_error(error)
        self.assertIsInstance(mapped, ProviderError)
        self.assertEqual(mapped.kind, ProviderErrorKind.RATE_LIMIT)
        self.assertEqual(as_provider_error(httpx.ConnectError("down")).kind,
                         ProviderErrorKind.UNAVAILABLE)
        plain = ValueError("bug")
        self.assertIs(as_provider_error(plain), plain)


@override_settings(AGENT={"ENCRYPTION_KEY": Fernet.generate_key().decode()})
class ConversationAndConnectionApiTests(TestCase):
    def setUp(self):
        self.user = make_user(staff=True)
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.connection = make_connection(provider="openai_compatible",
                                          base_url="http://127.0.0.1:9/v1", default_model="",
                                          models_cache=[{"id": "a", "thinking": ["low", "high"]},
                                                        {"id": "b", "thinking": []}])
        self.conversation = make_conversation(self.user, connection=self.connection, model="a")

    def update(self, data):
        return self.client.patch(f"/api/agent/conversations/{self.conversation.pk}/", data,
                                 format="json")

    def test_model_is_optional_and_falls_back_to_the_first_listed(self):
        self.assertEqual(self.connection.model_for(), "a")
        self.assertEqual(self.connection.model_for("b"), "b")

    def test_thinking_must_be_offered_and_is_dropped_when_the_model_changes(self):
        self.assertEqual(self.update({"thinking": "high"}).json()["thinking"], "high")
        self.assertEqual(self.update({"thinking": "medium"}).status_code, 400)
        self.assertEqual(self.update({"model": "b"}).json()["thinking"], "")

    def test_memory_cannot_be_turned_off(self):
        self.assertTrue(self.update({"use_memory": False}).json()["use_memory"])

    def test_extended_server_efforts_are_accepted_only_when_advertised(self):
        self.connection.models_cache = [{"id": "a", "thinking": ["minimal", "xhigh", "max"]}]
        self.connection.save(update_fields=['models_cache'])
        for level in ('minimal', 'xhigh', 'max'):
            response = self.update({'thinking': level})
            self.assertEqual(response.status_code, 200, response.json())
            self.assertEqual(response.json()['thinking'], level)
        self.assertEqual(self.update({'thinking': 'high'}).status_code, 400)

    def test_thinking_params_carry_the_style_from_metadata(self):
        self.connection.models_cache = [{"id": "a", "thinking": ["low"],
                                         "details": {"thinking_style": "budget"}}]
        self.connection.save()
        self.conversation.thinking = "low"
        self.assertEqual(thinking_params(self.conversation),
                         {"thinking": "low", "thinking_style": "budget"})
        self.conversation.thinking = ""
        self.assertEqual(thinking_params(self.conversation), {})

    @patch("agent.api.views_config.connection_actions.refresh_models")
    def test_base_url_defaults_to_the_kinds_preset(self, refresh):
        made = self.client.post("/api/agent/connections/", {"name": "Router"}, format="json")
        self.assertEqual(made.status_code, 201, made.content)
        self.assertEqual(LLMConnection.objects.get(name="Router").base_url,
                         "https://openrouter.ai/api/v1")
        made = self.client.post("/api/agent/connections/",
                                {"name": "Claude", "provider": "anthropic_compatible"},
                                format="json")
        self.assertEqual(made.status_code, 201, made.content)
        self.assertEqual(LLMConnection.objects.get(name="Claude").base_url,
                         "https://api.anthropic.com")
        self.assertEqual(refresh.call_count, 2)  # models are fetched on save
