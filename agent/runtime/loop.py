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
Every status transition commits with its event. Leaving ``running`` re-reads the run
under a transaction lock; a stale worker never overwrites a newer terminal status.
Pausing checks cancellation under that same lock: a requested Stop finishes cancelled
instead, so an approval pause cannot strand a cancelled run without a worker.

Failures: a connection that is missing or disabled, a DecryptionError, a UrlPolicyError or
an UnknownProviderKind finishes the run as failed with a message the user can act on.
``context_too_long`` triggers ``compaction.compact(..., force=True)`` and one retry of the
step. Any other ProviderError finishes failed (``run.error`` event with the message and
``retryable``). RunCancelled finishes cancelled. An unexpected exception is logged and
finishes failed with "internal error".
The guard covers claiming, writer setup and final writes. Short database transactions
retry SQLite lock errors up to four attempts (50/100/200 ms backoff); tool/model work is
never replayed by these retries. If failure events cannot be recorded, a conditional
fallback marks the run ``interrupted`` without an event. If even that database write
fails, queued/running are left for startup recovery and the executor logs the exception.
"""

import logging

from django.db import transaction
from django.db.models.functions import Coalesce
from django.utils import timezone

from agent.llm import registry
from agent.llm.base import ProviderError
from agent.llm.types import StopReason, tool_uses
from agent.models import Run
from agent.models.choices import RunStatus
from agent.runtime.events import EventWriter
from agent.runtime._db import retry_locked
from agent.runtime import compaction, context, dispatcher, limits, model_step
from agent.security.crypto import DecryptionError
from agent.security.url_policy import UrlPolicyError
from agent.tools.registry import build_catalogue

logger = logging.getLogger('agent')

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
    claimed = False
    try:
        claimed, run, events = _claim(run_id)
        if not claimed:
            return run.status
        try:
            _advance(run, events)
        except model_step.RunCancelled:
            finish(run, RunStatus.CANCELLED, events=events)
        except ProviderError as error:
            finish(run, RunStatus.FAILED, events=events, error=error.message, retryable=error.retryable)
        except (DecryptionError, UrlPolicyError, registry.UnknownProviderKind) as error:
            finish(run, RunStatus.FAILED, events=events, error=str(error))
        return run.status
    except Exception:
        logger.exception('Run %s failed', run_id)
        return _worker_failed(run_id, claimed)


@retry_locked
@transaction.atomic
def _claim(run_id):
    now = timezone.now()
    claimed = Run.objects.filter(pk=run_id, status__in=CLAIMABLE_STATUSES).update(
        status=RunStatus.RUNNING, active_since=now, started_at=Coalesce('started_at', now))
    run = Run.objects.select_related('conversation__connection', 'conversation__owner').get(pk=run_id)
    events = EventWriter(run_id) if claimed else None
    if claimed:
        events.status(RunStatus.RUNNING)
    return claimed, run, events


def _worker_failed(run_id, claimed):
    """Persist failure even if writer construction failed; never steal another claim."""
    statuses = (RunStatus.RUNNING,) if claimed else CLAIMABLE_STATUSES
    try:
        return _record_worker_failure(run_id, statuses)
    except Exception:
        logger.exception('Could not record failure events for run %s', run_id)
        # A broken event store must not keep the conversation active. If the database
        # itself stays unavailable this also raises: queued/running remain recoverable
        # at process startup, and the executor observes/logs the exception.
        return _interrupt_worker(run_id, statuses)


@retry_locked
@transaction.atomic
def _record_worker_failure(run_id, statuses):
    run = Run.objects.select_for_update().get(pk=run_id)
    if run.status not in statuses:
        return run.status
    run.active_seconds = limits.active_seconds(run)
    run.status, run.error = RunStatus.FAILED, 'internal error'
    run.active_since, run.finished_at = None, timezone.now()
    run.save(update_fields=['status', 'error', 'active_since', 'active_seconds', 'finished_at'])
    events = EventWriter(run_id)
    events.emit('run.error', message=run.error, retryable=False)
    events.status(run.status)
    return run.status


@retry_locked
def _interrupt_worker(run_id, statuses):
    Run.objects.filter(pk=run_id, status__in=statuses).update(
        status=RunStatus.INTERRUPTED, active_since=None, error='internal error')
    return Run.objects.get(pk=run_id).status


def finish(run: Run, status: str, *, events: EventWriter, error: str = "",
           retryable: bool = False) -> None:
    """Set a final status with ``finished_at`` and ``error``, add the active stretch to
    ``active_seconds`` and clear ``active_since``, emit ``run.error`` (for failed, with
    ``retryable``) and then ``run.status``, in one transaction. A stale worker cannot
    change a run that has already left ``running``."""
    _leave_running(run, status, events=events, retryable=retryable,
                   finished_at=timezone.now(), error=error)


def _advance(run, events):
    from agent.runtime.runs import ConnectionUnusable, usable_connection

    budget = limits.effective_limits()
    try:
        connection = usable_connection(run.conversation)
    except ConnectionUnusable as error:
        finish(run, RunStatus.FAILED, events=events, error=error.message)
        return
    config = registry.connection_config(connection, timeout_s=budget.model_timeout_s)
    provider = registry.provider_factory(config.kind)(config)
    catalogue = build_catalogue(run.conversation)
    if catalogue.offers_mcp and not run.tainted:
        # Tool descriptions are MCP content the model reads before any call (SPEC 8.5).
        run.tainted = True
        run.save(update_fields=['tainted'])
    while True:
        run.refresh_from_db()
        if run.cancel_requested:
            raise model_step.RunCancelled
        pending = dispatcher.pending_tool_uses(run.conversation)
        if pending:
            if dispatcher.resolve(run, pending, catalogue=catalogue, events=events) == dispatcher.Outcome.NEEDS_APPROVAL:
                _leave_running(run, RunStatus.AWAITING_APPROVAL, events=events)
                return
            continue
        breach = limits.breached_limit(run, budget)
        if breach:
            finish(run, RunStatus.FAILED, events=events, error=breach)
            return
        step = _step(run, provider, catalogue, config.context_window, events, budget)
        if step is None:  # Compaction or the failed attempt consumed the remaining budget.
            return
        if step.stop_reason == StopReason.REFUSED:
            finish(run, RunStatus.FAILED, events=events, error=REFUSED_MESSAGE)
            return
        if not tool_uses(step.message):
            error = MAX_TOKENS_MESSAGE if step.stop_reason == StopReason.MAX_TOKENS else ''
            finish(run, RunStatus.FAILED if error else RunStatus.COMPLETED,
                   events=events, error=error)
            return


def _step(run, provider, catalogue, context_window, events, budget):
    compaction.compact(run, provider, context_window=context_window, events=events)
    try:
        return _model_call(run, provider, catalogue, events, budget)
    except ProviderError as error:
        if error.kind != 'context_too_long':
            raise
        if not _budget_available(run, budget, events):
            return None
        compaction.compact(run, provider, context_window=context_window, events=events, force=True)
        return _model_call(run, provider, catalogue, events, budget)


def _budget_available(run, budget, events):
    run.refresh_from_db()
    if run.cancel_requested:
        raise model_step.RunCancelled
    breach = limits.breached_limit(run, budget)
    if breach:
        finish(run, RunStatus.FAILED, events=events, error=breach)
    return not breach


def _model_call(run, provider, catalogue, events, budget):
    if not _budget_available(run, budget, events):
        return None
    request = context.build(run, catalogue=catalogue)
    return model_step.run(run, request, provider=provider, events=events)


@retry_locked
def _leave_running(run, status, *, events, retryable=False, **fields):
    with transaction.atomic():
        run.refresh_from_db(from_queryset=Run.objects.select_for_update())
        if run.status != RunStatus.RUNNING:
            return
        if status == RunStatus.AWAITING_APPROVAL and run.cancel_requested:
            status = RunStatus.CANCELLED
            fields.update(finished_at=timezone.now(), error='')
        run.active_seconds = limits.active_seconds(run)
        run.active_since, run.status = None, status
        for key, value in fields.items():
            setattr(run, key, value)
        run.save(update_fields=['active_seconds', 'active_since', 'status', *fields])
        if status == RunStatus.FAILED:
            events.emit('run.error', message=run.error, retryable=retryable)
        events.status(status)
