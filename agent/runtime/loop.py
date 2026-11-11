"""The step loop (SPEC 7.1, 7.2, 7.6). Contract stub.

``advance(run_id)`` holds all state in the database, so it can be called again at any
time: after an approval, after a restart, after a resume. It calls no provider or tool
directly; it orders the other runtime parts::

    load the run; return its status unless queued, running, awaiting_approval or interrupted
    if interrupted: dispatcher.close_gaps(conversation)
    set running (started_at on first start), emit run.status
    limits    = limits.effective_limits()
    provider  = llm.registry.build_provider(conversation.connection,
                                            timeout_s=limits.model_timeout_s)
    catalogue = tools.registry.build_catalogue(conversation)
    repeat:
        if cancel requested            -> finish cancelled
        if limits.breached_limit(run)  -> finish failed with that message
        pending = dispatcher.pending_tool_uses(conversation)
        if pending:
            if dispatcher.resolve(...) is NEEDS_APPROVAL -> set awaiting_approval; return
            continue
        compaction.compact(run, provider, events=...)        (only acts when needed)
        request = context.build(run, catalogue=catalogue)
        step    = model_step.run(run, request, provider=provider, events=...)
        if step.message has no tool_use -> finish completed

Failures: a connection that is missing or disabled, a DecryptionError, a UrlPolicyError or
an UnknownProviderKind finishes the run as failed with a message the user can act on.
``context_too_long`` triggers ``compaction.compact(..., force=True)`` and one retry of the
step. Any other ProviderError finishes failed (``run.error`` event with the message and
``retryable``). RunCancelled finishes cancelled. An unexpected exception is logged and
finishes failed with "internal error".
"""

from agent.models import Run
from agent.runtime.events import EventWriter

RESUMABLE_STATUSES = ("queued", "running", "awaiting_approval", "interrupted")


def advance(run_id: int) -> str:
    """Advance the run as far as it can go; return its status afterwards."""
    raise NotImplementedError


def finish(run: Run, status: str, *, events: EventWriter, error: str = "",
           retryable: bool = False) -> None:
    """Set a final status with ``finished_at`` and ``error``, emit ``run.error`` (for
    failed, with ``retryable``) and then ``run.status``."""
    raise NotImplementedError
