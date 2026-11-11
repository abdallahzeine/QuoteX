"""Module settings with defaults. The only code that reads ``settings.AGENT`` (SPEC 4.1, 15).

Usage: ``from agent.conf import agent_conf`` then ``agent_conf.LIMITS["max_steps"]``.
Values are read on every access, so ``override_settings(AGENT={...})`` works in tests.
A dict-valued default is merged one level deep with the override, so an override may name
only the keys it changes. Every access returns a fresh copy.
"""

import copy

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

DEFAULTS = {
    # SPEC 7.5. AgentSettings.limits overrides these per workspace at run time.
    "LIMITS": {
        "max_steps": 40,
        "max_run_seconds": 900,
        "max_tool_result_chars": 20_000,
        "max_concurrent_runs": 2,
        "model_timeout_s": 120,
    },
    # SPEC 5: RunEvent pruning. The executor's pool size is LIMITS["max_concurrent_runs"].
    "EVENT_RETENTION_DAYS": 7,
    # Run advance(run_id) in the calling thread instead of the pool. Tests set this.
    "RUN_INLINE": False,
    # SPEC 6.5: retries of retryable provider errors, seconds to wait before each.
    "RETRY_BACKOFF_S": (2, 6),
    # SPEC 7.7: text.delta coalescing.
    "DELTA_FLUSH_MS": 100,
    "DELTA_FLUSH_CHARS": 200,
    # SPEC 7.4: compact when the estimated input passes this share of the context window.
    "COMPACTION_THRESHOLD": 0.75,
    # Used when a connection's params give no context_window or max_output_tokens; applied
    # only by llm.registry.connection_config, so the runtime always gets numbers.
    "DEFAULT_CONTEXT_WINDOW": 32_000,
    "DEFAULT_MAX_OUTPUT_TOKENS": 4_096,
    # SPEC 7.3 and 8.5 defaults for a new AgentSettings row.
    "DEFAULT_PERMISSION_MODE": "auto",
    "MEMORY_WRITE_MODE": "auto",
    "SEARCH_BACKEND": "duckduckgo",
    # SPEC 11.
    "MEMORY": {
        "title_max_chars": 120,
        "content_max_chars": 2_000,
        "prompt_pinned_chars": 4_000,
        "prompt_index_titles": 50,
        "search_limit": 8,
    },
    "MEMORY_STORE": "agent.memory.store.KeywordMemoryStore",
    # SPEC 8.4.
    "WEB": {
        "search_max_results": 5,
        "fetch_max_chars": 12_000,
        "fetch_max_bytes": 2 * 1024 * 1024,
        "fetch_timeout_s": 20,
        "fetch_max_redirects": 5,
    },
    # SPEC 9.
    "MCP": {
        "default_timeout_s": 60,
        "test_max_s": 30,
        "idle_close_s": 600,
        # What the model reads about a server's tools is untrusted text; it is bounded
        # when a test stores it. Longer descriptions are cut, further tools left out.
        "max_description_chars": 1_500,
        "max_tools_per_server": 100,
    },
    # SPEC 10.3.
    "SKILLS": {
        "max_body_chars": 50_000,
        "max_files": 50,
        "max_file_bytes": 200 * 1024,
        "max_total_bytes": 2 * 1024 * 1024,
        "max_description_chars": 1_024,
        # The system prompt lists enabled skills as "name: description". It stops at the
        # first limit reached and says how many were left out.
        "max_index_skills": 100,
        "max_index_chars": 12_000,
    },
    # SPEC 14. ENCRYPTION_KEY overrides the AGENT_ENCRYPTION_KEY environment variable.
    # ENV_FILE is where a generated key is appended; None means BASE_DIR / ".env".
    "ENCRYPTION_KEY": None,
    "ENV_FILE": None,
}


class AgentConf:
    def __getattr__(self, name):
        if name not in DEFAULTS:
            raise AttributeError(f"agent_conf has no setting {name!r}")
        overrides = _overrides()
        value = copy.deepcopy(DEFAULTS[name])
        if name not in overrides:
            return value
        override = copy.deepcopy(overrides[name])
        if isinstance(value, dict) and isinstance(override, dict):
            return {**value, **override}
        return override


def _overrides():
    overrides = getattr(settings, "AGENT", None) or {}
    unknown = sorted(set(overrides) - set(DEFAULTS))
    if unknown:
        raise ImproperlyConfigured(f"Unknown AGENT settings: {', '.join(unknown)}")
    return overrides


agent_conf = AgentConf()
