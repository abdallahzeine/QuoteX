"""Step, time and size limits (SPEC 7.5). Contract stub: bodies are not written yet."""

from dataclasses import dataclass
from datetime import datetime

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
    raise NotImplementedError


def breached_limit(run: Run, limits: Limits, *, now: datetime | None = None) -> str | None:
    """The limit a run has exceeded, or None (SPEC 7.2, 7.5).

    ``STEP_LIMIT_MESSAGE`` when ``run.steps >= limits.max_steps`` (checked before a model
    call, so ``max_steps`` model calls are allowed); ``TIME_LIMIT_MESSAGE`` when more than
    ``max_run_seconds`` have passed since ``run.started_at``. The loop then finishes the
    run as failed with this message; the user can send "continue".
    """
    raise NotImplementedError


def truncate_result(text: str, limit: int) -> str:
    """``text`` unchanged when it fits; otherwise its first ``limit`` characters followed by
    a note that it was cut, giving the original length and telling the model to narrow
    the request (a search term, a smaller page or a more specific tool) (SPEC 7.5).
    """
    raise NotImplementedError
