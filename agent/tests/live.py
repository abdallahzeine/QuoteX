"""The live tier's harness (SPEC 17). Live tests call a real model.

They read exactly ``BASE_URL``, ``API_KEY`` and ``MODEL_ID`` from ``os.environ`` (set in
the shell, or in ``.env`` beside ``manage.py``, which ``main/settings.py`` loads). Mark
every live test, or its class, with ``@live_test``; it is skipped when any variable is
missing or empty. Modules are named ``test_live_*.py``.

Use ``live_provider()`` for a ready adapter and ``live_connection()`` for a ready
``LLMConnection`` row (the key encrypted with the test key). Hosted free models are often
rate-limited, so wrap model calls in ``with_retry`` (``check_with_retry`` for ``check()``,
which reports failures instead of raising). Assert behaviour, never wording, and never a
choice the model is free to make: a small local model must pass when the adapter is right.
"""

import os
import time
import unittest

from agent.llm.base import ConnectionConfig, ProviderError
from agent.llm.openai_compat import OpenAICompatibleProvider
from agent.models import LLMConnection
from agent.security import crypto

LIVE_ENV = ("BASE_URL", "API_KEY", "MODEL_ID")
LIVE_TIMEOUT_S = 300  # local models are slow; reasoning models think before answering
LIVE_MAX_OUTPUT_TOKENS = 4_096
LIVE_CONTEXT_WINDOW = 32_000
RETRY_WAITS_S = (5, 15, 30)
SKIP_MESSAGE = ("Live tier: set BASE_URL, API_KEY and MODEL_ID (in the environment or in "
                ".env beside manage.py) to run tests against a real model.")


def live_values() -> dict[str, str]:
    """The three variables, or {} when any of them is missing or empty."""
    values = {name: os.environ.get(name, "").strip() for name in LIVE_ENV}
    return values if all(values.values()) else {}


def live_test(test):
    """Skip ``test`` (a function or a TestCase class) unless the live tier is configured."""
    return unittest.skipUnless(live_values(), SKIP_MESSAGE)(test)


def live_config(**overrides) -> ConnectionConfig:
    values = live_values()
    fields = dict(kind=OpenAICompatibleProvider.kind, base_url=values["BASE_URL"],
                  api_key=values["API_KEY"], default_model=values["MODEL_ID"],
                  max_output_tokens=LIVE_MAX_OUTPUT_TOKENS,
                  context_window=LIVE_CONTEXT_WINDOW, timeout_s=LIVE_TIMEOUT_S,
                  name="Live")
    fields.update(overrides)
    return ConnectionConfig(**fields)


def live_provider(**overrides) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(live_config(**overrides))


def live_connection(**fields) -> LLMConnection:
    values = live_values()
    row = dict(name="Live", provider=OpenAICompatibleProvider.kind,
               base_url=values["BASE_URL"], encrypted_api_key=crypto.encrypt(values["API_KEY"]),
               default_model=values["MODEL_ID"], is_default=True,
               params={"max_output_tokens": LIVE_MAX_OUTPUT_TOKENS,
                       "context_window": LIVE_CONTEXT_WINDOW})
    row.update(fields)
    return LLMConnection.objects.create(**row)


def check_with_retry(provider, waits=RETRY_WAITS_S):
    """``provider.check()``, run again after a wait while it reports a rate limit (429).
    ``check`` never raises ProviderError, so ``with_retry`` cannot help it."""
    for wait in (*waits, None):
        result = provider.check()
        if result.ok or "429" not in result.message or wait is None:
            return result
        time.sleep(wait)


def with_retry(call, waits=RETRY_WAITS_S):
    """Run ``call()``, retrying retryable ProviderErrors (rate limits, outages)."""
    for wait in (*waits, None):
        try:
            return call()
        except ProviderError as error:
            if not error.retryable or wait is None:
                raise
            time.sleep(wait)
