"""The step loop (SPEC 7.1, 7.2, 7.6). Contract stub.

``advance(run_id)`` holds all state in the database, so it can be called again at any
time: after an approval, after a resume. It calls no provider or tool directly; it orders
the other runtime parts::

    claim the run (below); if the claim fails, return the run's status and do nothing
    emit run.status "running"
    limits    = limits.effective_limits()
    config    = llm.registry.connection_config(conversation.connection,
                                               timeout_s=limits.model_timeout_s)
    provider  = llm.registry.provider_factory(config.kind)(config)
    catalogue = tools.registry.build_catalogue(conversation)
    repeat:
        if cancel requested            -> finish cancelled
        pending = dispatcher.pending_tool_uses(conversation)
        if pending:
            if dispatcher.resolve(...) is NEEDS_APPROVAL -> pause as awaiting_approval; return
            continue
        if limits.breached_limit(run)  -> finish failed with that message
        compaction.compact(run, provider, context_window=config.context_window,
                           events=...)                       (only acts when needed)
        request = context.build(run, catalogue=catalogue)
        step    = model_step.run(run, request, provider=provider, events=...)
        by step.stop_reason (the message is stored in every case):
            refused                    -> finish failed with REFUSED_MESSAGE
            any other, with tool_use   -> continue (the calls are resolved next)
            max_tokens, no tool_use    -> finish failed with MAX_TOKENS_MESSAGE
            end, no tool_use           -> finish completed

A ``max_tokens`` stop with tool uses continues: arguments cut off by the limit arrive as
``invalid_arguments`` and the dispatcher answers them with an error. A ``refused`` stop
never runs the tool uses of that message; ``close_gaps`` answers them before the next
message.

Claim: one conditional update, ``Run.objects.filter(pk=run_id,
status__in=CLAIMABLE_STATUSES).update(status="running", active_since=now,
started_at=Coalesce("started_at", now))``. Only the caller whose update changed a row goes
on, so ``advance`` never runs twice on one run: a second caller finds ``running`` (not
claimable) and returns. ``interrupted`` and ``failed`` runs are not claimable either;
``runs.resume`` first answers their open tool uses and queues them again.

Limits are checked only immediately before a model call and its compaction, after any
pending tool calls are resolved, so tool calls the model already requested are always
answered (``limits`` module docstring).

Active time: every move out of ``running`` (pausing as ``awaiting_approval``, or
``finish``) adds the seconds since ``active_since`` to ``active_seconds`` and clears
``active_since``, in the same update as the status.

Failures: a connection that is missing or disabled, a DecryptionError, a UrlPolicyError or
an UnknownProviderKind finishes the run as failed with a message the user can act on.
``context_too_long`` triggers ``compaction.compact(..., force=True)`` and one retry of the
step. Any other ProviderError finishes failed (``run.error`` event with the message and
``retryable``). RunCancelled finishes cancelled. An unexpected exception is logged and
finishes failed with "internal error".
"""

from agent.models import Run
from agent.models.choices import RunStatus
from agent.runtime.events import EventWriter

MAX_TOKENS_MESSAGE = ("The reply was cut off at the output token limit. Raise the "
                      "connection's max output tokens, or ask for a shorter answer.")
REFUSED_MESSAGE = "The provider refused to answer (content filter)."

# Statuses ``advance`` can claim: a queued run (new, or resumed by ``runs.resume``) and a
# run whose approvals were all decided (``runs.approve`` submits it). ``running`` is not
# claimable: a run that is running already has its worker.
CLAIMABLE_STATUSES = (RunStatus.QUEUED, RunStatus.AWAITING_APPROVAL)
# Statuses ``runs.resume`` accepts (the user's "resume"); it queues the run again.
RESUMABLE_STATUSES = (RunStatus.FAILED, RunStatus.INTERRUPTED)


def advance(run_id: int) -> str:
    """Claim the run and advance it as far as it can go; return its status afterwards.
    When the claim fails, return the current status without changing anything."""
    raise NotImplementedError


def finish(run: Run, status: str, *, events: EventWriter, error: str = "",
           retryable: bool = False) -> None:
    """Set a final status with ``finished_at`` and ``error``, add the active stretch to
    ``active_seconds`` and clear ``active_since``, emit ``run.error`` (for failed, with
    ``retryable``) and then ``run.status``."""
    raise NotImplementedError
