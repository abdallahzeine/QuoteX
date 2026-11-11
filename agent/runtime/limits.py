"""Step, time and size limits (SPEC 7.5). Contract stub: bodies are not written yet.

Limits are checked only immediately before a model call (and the compaction that precedes
it), never before tool calls the model already requested: those are always answered first,
so a breach never leaves a ``tool_use`` without a result.

The time limit counts active time only (``Run.active_seconds`` plus the current stretch
since ``Run.active_since``): approval waits, queueing and process downtime do not count.
A resumed run (``runs.resume``) starts with ``steps`` and ``active_seconds`` at 0, so it
gets the full step and time budget again.
"""

from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone

from agent.conf import agent_conf
from agent.models import AgentSettings, Run

STEP_LIMIT_MESSAGE = "step limit reached"
TIME_LIMIT_MESSAGE = "time limit reached"


@dataclass(frozen=True)
class Limits:
    max_steps: int
    max_run_seconds: int
    max_tool_result_chars: int
    max_concurrent_runs: int
    model_timeout_s: int


def effective_limits(settings: AgentSettings | None = None) -> Limits:
    """``agent_conf.LIMITS`` overridden by ``settings.limits`` (``AgentSettings.load()``
    when None). Unknown keys in ``settings.limits`` are ignored; values are ints.
    """
    row = settings if settings is not None else AgentSettings.load()
    merged = agent_conf.LIMITS | {key: value for key, value in (row.limits or {}).items()
                                  if key in Limits.__dataclass_fields__}
    return Limits(**{key: int(merged[key]) for key in Limits.__dataclass_fields__})


def active_seconds(run: Run, *, now: datetime | None = None) -> float:
    """``run.active_seconds`` plus, while ``run.active_since`` is set, the seconds from it
    to ``now`` (default ``timezone.now()``)."""
    total = run.active_seconds
    if run.active_since is not None:
        total += ((now or timezone.now()) - run.active_since).total_seconds()
    return total


def breached_limit(run: Run, limits: Limits, *, now: datetime | None = None) -> str | None:
    """The limit a run has exceeded, or None (SPEC 7.2, 7.5). Called by the loop only
    immediately before a model call (see the module docstring).

    ``STEP_LIMIT_MESSAGE`` when ``run.steps >= limits.max_steps`` (so ``max_steps`` model
    calls are allowed); ``TIME_LIMIT_MESSAGE`` when ``active_seconds(run, now=now)`` exceeds
    ``max_run_seconds``. The loop then finishes the run as failed with this message; the
    user can send "continue" or resume the run.
    """
    if run.steps >= limits.max_steps:
        return STEP_LIMIT_MESSAGE
    if active_seconds(run, now=now) > limits.max_run_seconds:
        return TIME_LIMIT_MESSAGE
    return None


def truncate_result(text: str, limit: int) -> str:
    """``text`` unchanged when it fits; otherwise its first ``limit`` characters followed by
    a note that it was cut, giving the original length and telling the model to narrow
    the request (a search term, a smaller page or a more specific tool) (SPEC 7.5).
    """
    if len(text) <= limit:
        return text
    note = (f"[Result cut at {limit} of {len(text)} characters. Narrow the request: use a "
            "search term, a smaller page or a more specific tool.]")
    return f"{text[:limit]}\n\n{note}"
