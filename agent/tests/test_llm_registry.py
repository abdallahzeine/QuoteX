"""Provider registry: kinds, presets and building a provider from a row (SPEC 6.1, 6.4)."""

from django.test import TestCase, override_settings

from agent.llm import registry
from agent.llm.base import ConnectionConfig, LLMProvider, ProviderError, ProviderErrorKind
from agent.llm.openai_compat import OpenAICompatibleProvider
from agent.models import LLMConnection
from agent.security import crypto
from agent.security.url_policy import UrlPolicyError


class ProviderErrorTests(TestCase):
    def test_retryable_follows_the_kind_unless_given(self):
        expected = {"auth": False, "rate_limit": True, "unavailable": True,
                    "bad_request": False, "context_too_long": False}
        for kind, retryable in expected.items():
            with self.subTest(kind=kind):
                error = ProviderError(kind, "message")
                self.assertEqual(error.kind, ProviderErrorKind(kind))
                self.assertEqual(error.retryable, retryable)
        self.assertTrue(ProviderError("bad_request", "m", retryable=True).retryable)
        with self.assertRaises(ValueError):
            ProviderError("teapot", "m")

    def test_adapters_satisfy_the_protocol(self):
        provider = OpenAICompatibleProvider(ConnectionConfig(kind="openai_compatible"))
        self.assertIsInstance(provider, LLMProvider)


class KindTests(TestCase):
    def test_ships_openai_anthropic_and_google_kinds(self):
        self.assertEqual(registry.provider_kinds(),
                         ("openai_compatible", "anthropic_compatible", "google"))
        self.assertIs(registry.provider_factory("openai_compatible"), OpenAICompatibleProvider)
        self.assertEqual(set(registry.KIND_LABELS), set(registry.provider_kinds()))

    def test_unknown_kind(self):
        with self.assertRaises(registry.UnknownProviderKind):
            registry.provider_factory("anthropic")

    def test_register_kind_and_undo(self):
        received = []

        def factory(config):
            received.append(config)
            return "provider"

        undo = registry.register_kind("fake", factory)
        try:
            self.assertIn("fake", registry.provider_kinds())
            connection = LLMConnection.objects.create(name="F", provider="fake")
            self.assertEqual(registry.build_provider(connection), "provider")
            self.assertEqual(received[0].kind, "fake")
            with self.assertRaises(ValueError):
                registry.register_kind("fake", factory)
        finally:
            undo()
        self.assertNotIn("fake", registry.provider_kinds())

    def test_presets_are_data(self):
        names = [preset.name for preset in registry.PRESETS]
        self.assertEqual(names, ["OpenRouter", "OpenAI", "LM Studio", "Ollama", "Anthropic",
                                 "Google Gemini"])
        self.assertEqual(registry.PRESETS[0].base_url, registry.DEFAULT_BASE_URL)
        for preset in registry.PRESETS:
            with self.subTest(preset=preset.name):
                self.assertIn(preset.kind, registry.provider_kinds())
                self.assertTrue(preset.base_url.startswith(("https://", "http://localhost")))


class ConnectionConfigTests(TestCase):
    def test_built_from_the_row_with_the_key_decrypted(self):
        connection = LLMConnection.objects.create(
            name="Router", base_url="https://openrouter.ai/api/v1",
            encrypted_api_key=crypto.encrypt("sk-or-secret"), default_model="m1",
            params={"max_output_tokens": 2048, "context_window": 64000, "temperature": 0.3,
                    "extra": {"top_k": 4}},
        )
        config = registry.connection_config(connection)
        self.assertEqual(config, ConnectionConfig(
            kind="openai_compatible", base_url="https://openrouter.ai/api/v1",
            api_key="sk-or-secret", default_model="m1", max_output_tokens=2048,
            context_window=64000, temperature=0.3, extra={"top_k": 4}, timeout_s=120,
            connection_id=connection.id, name="Router"))

    @override_settings(AGENT={"LIMITS": {"model_timeout_s": 300}})
    def test_timeout_comes_from_the_limits_unless_given(self):
        connection = LLMConnection.objects.create(name="L", base_url="http://localhost:1/v1")
        self.assertEqual(registry.connection_config(connection).timeout_s, 300)
        self.assertEqual(registry.connection_config(connection, timeout_s=5).timeout_s, 5)

    def test_missing_params_take_the_module_defaults_and_no_key_is_empty(self):
        # DEFAULT_CONTEXT_WINDOW and DEFAULT_MAX_OUTPUT_TOKENS apply here and only here, so
        # the runtime (compaction, model calls) always has numbers to work with.
        connection = LLMConnection.objects.create(name="L", base_url="http://localhost:1/v1")
        config = registry.connection_config(connection)
        self.assertEqual((config.api_key, config.max_output_tokens, config.context_window,
                          config.temperature, dict(config.extra)), ("", 4_096, 32_000, None, {}))
        with override_settings(AGENT={"DEFAULT_CONTEXT_WINDOW": 8_000,
                                      "DEFAULT_MAX_OUTPUT_TOKENS": 512}):
            config = registry.connection_config(connection)
        self.assertEqual((config.max_output_tokens, config.context_window), (512, 8_000))

    def test_url_policy_runs_before_each_use(self):
        for url in ("", "http://8.8.8.8/v1", "https://user:pw@host/v1"):
            with self.subTest(url=url):
                connection = LLMConnection(name="Bad", base_url=url)
                with self.assertRaises(UrlPolicyError):
                    registry.connection_config(connection)

    def test_undecryptable_key_is_reported(self):
        connection = LLMConnection(name="K", base_url="https://h/v1", encrypted_api_key="junk")
        with self.assertRaises(crypto.DecryptionError):
            registry.connection_config(connection)

    def test_build_provider_for_openai_compatible(self):
        connection = LLMConnection.objects.create(name="O", base_url="https://api.openai.com/v1")
        provider = registry.build_provider(connection)
        self.assertIsInstance(provider, OpenAICompatibleProvider)
        self.assertEqual(provider.config.base_url, "https://api.openai.com/v1")
