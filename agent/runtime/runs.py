"""Run control: what the API's run endpoints call (SPEC 3.1, 7.1, 7.6, 12). Contract stub.

The views stay thin: they parse, call one function here, and map a ``RunControlError`` to
its ``status_code`` with ``{"detail": error.message}``. Each function takes the
conversation or run already checked for ownership, re-reads what it needs inside a
transaction, and hands work to the worker only after the transaction commits
(``transaction.on_commit(lambda: executor.submit(run.id))``).

Rules shared by ``send_message`` and ``resume``:

- One active run per conversation (SPEC 5; ``ACTIVE_RUN_STATUSES``). A second one is
  refused with ``RunActive``: when an active run is found, and also when the
  ``agent_one_active_run_per_conversation`` constraint raises ``IntegrityError`` because
  another request won the race. Nothing the call wrote survives the refusal.
- The connection must be usable (``usable_connection``): a conversation whose connection
  was removed (``connection`` is None, SPEC 6.1), is disabled, or whose model the last
  "Test connection" found unable to call tools is refused with ``ConnectionUnusable``.
"""

from typing import Sequence

from django.db import transaction
from django.utils import timezone

from agent.models import Conversation, LLMConnection, Run
from agent.runtime.dispatcher import ApprovalDecision
from agent.runtime import dispatcher, executor, _run_control
from agent.runtime.events import EventWriter

CONNECTION_REMOVED = "This conversation's connection was removed; choose a connection."
CONNECTION_DISABLED = "The connection {name} is disabled; choose another connection."
MODEL_CANNOT_CALL_TOOLS = ("The model {model} cannot call tools (found by Test connection); "
                           "choose another model or connection.")


class RunControlError(Exception):
    """A refused run-control request. ``message`` is safe to show; ``status_code`` is the
    HTTP status the API answers with."""

    status_code = 400

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class RunActive(RunControlError):
    """The conversation already has a queued, running or awaiting-approval run."""

    status_code = 409


class ConnectionUnusable(RunControlError):
    """The conversation's connection is removed or disabled, or its model cannot call
    tools."""

    status_code = 409


class InvalidMessage(RunControlError):
    """The message text is empty after stripping."""


class NotAwaitingApproval(RunControlError):
    """Decisions were sent for a run that is not ``awaiting_approval``."""

    status_code = 409


class InvalidDecision(RunControlError):
    """A decision names a tool call that is not a pending call of the run."""


class NotResumable(RunControlError):
    """The run is not ``failed`` or ``interrupted``, or it is not the conversation's
    latest run."""

    status_code = 409


def usable_connection(conversation: Conversation) -> LLMConnection:
    """The conversation's connection, or ``ConnectionUnusable``: ``CONNECTION_REMOVED`` when
    it is None, ``CONNECTION_DISABLED`` when not enabled, ``MODEL_CANNOT_CALL_TOOLS`` when
    ``connection.supports_tools(conversation.model)`` is False. A connection never tested
    for that model (None) is allowed."""
    connection = conversation.connection
    if connection is None:
        raise ConnectionUnusable(CONNECTION_REMOVED)
    if not connection.enabled:
        raise ConnectionUnusable(CONNECTION_DISABLED.format(name=connection.name))
    if connection.supports_tools(conversation.model) is False:
        raise ConnectionUnusable(MODEL_CANNOT_CALL_TOOLS.format(
            model=conversation.model or connection.default_model))
    return connection


def send_message(conversation: Conversation, text: str) -> Run:
    """Store a user message and start a run for it (``POST conversations/<id>/messages/``).

    In one transaction, in this order:

    1. ``text`` stripped; empty raises ``InvalidMessage``. ``usable_connection``.
    2. Refuse with ``RunActive`` if the conversation has an active run.
    3. ``dispatcher.close_gaps(conversation)``: tool uses left open by an earlier run
       (cancelled, interrupted, failed) are answered before the new message is stored.
    4. Store the message (role ``user``, one TextBlock, the next ``seq``). When it is the
       conversation's first message and ``title`` is blank, ``title`` becomes its first
       ``Conversation.TITLE_LENGTH`` (60) characters.
    5. Create the ``Run`` (``queued``); an ``IntegrityError`` from the one-active-run
       constraint rolls everything back and raises ``RunActive``.

    After commit, ``executor.submit(run.id)``. Returns the run (``202`` in the API).
    """
    return _run_control.send_message(conversation, text)


def approve(run: Run, decisions: Sequence[ApprovalDecision]) -> Run:
    """Record the user's approval decisions (``POST runs/<id>/approvals/``).

    ``NotAwaitingApproval`` unless the run is ``awaiting_approval``. Calls
    ``dispatcher.apply_decisions`` (its ValueError becomes ``InvalidDecision``); when it
    returns True (nothing left pending), ``executor.submit(run.id)`` after commit; the
    worker's ``loop.advance`` claims the ``awaiting_approval`` run. Returns the run,
    reloaded.
    """
    with transaction.atomic():
        run = Run.objects.select_for_update().get(pk=run.pk)
        if run.status != 'awaiting_approval':
            raise NotAwaitingApproval('This run is not awaiting approval.')
        try:
            done = dispatcher.apply_decisions(run, decisions)
        except ValueError as error:
            raise InvalidDecision(str(error)) from error
        if done:
            transaction.on_commit(lambda: executor.submit(run.id))
        run.refresh_from_db()
    return run


def cancel(run: Run) -> Run:
    """Request cancellation (``POST runs/<id>/cancel/``). Idempotent.

    - ``queued`` or ``running``: sets ``cancel_requested``; the worker finishes the run as
      ``cancelled`` at its next check (between steps, stream chunks and tool calls).
    - ``awaiting_approval``: no worker is watching, so after setting ``cancel_requested``
      it finishes the run directly: a conditional update (status still
      ``awaiting_approval``) to ``cancelled`` with ``finished_at``, then a ``run.status``
      event (``EventWriter``). If an approval claimed the run first, the update changes
      nothing and the worker sees ``cancel_requested``. The pending calls stay unanswered;
      ``close_gaps`` answers them (NOT_EXECUTED) before the next message.
    - Any other status: nothing changes.

    Returns the run, reloaded.
    """
    with transaction.atomic():
        Run.objects.filter(pk=run.pk, status__in=['queued', 'running', 'awaiting_approval']).update(
            cancel_requested=True)
        changed = Run.objects.filter(pk=run.pk, status='awaiting_approval').update(
            status='cancelled', finished_at=timezone.now())
        if changed:
            EventWriter(run.id).status('cancelled')
        return Run.objects.get(pk=run.pk)


def resume(run: Run) -> Run:
    """Continue a stopped run (``POST runs/<id>/resume/``).

    ``NotResumable`` unless ``run.status`` is in ``loop.RESUMABLE_STATUSES`` (``failed`` or
    ``interrupted``) and the run is the conversation's latest run (highest
    ``created_at``, then ``id``); a run with a later run after it can never be resumed.
    ``usable_connection`` applies. In one transaction: ``dispatcher.close_gaps``, then a
    conditional update (status unchanged since it was read) that resets the run for a fresh
    budget and queues it: ``status`` ``queued``, ``error`` "", ``finished_at`` None,
    ``cancel_requested`` False, ``steps`` 0, ``active_seconds`` 0, ``active_since`` None.
    ``usage``, ``tainted`` (the context still holds what tainted it) and ``started_at``
    are kept. An ``IntegrityError`` from the one-active-run constraint raises
    ``RunActive``; an update that changed nothing raises ``NotResumable``. Emits
    ``run.status`` "queued"; after commit, ``executor.submit(run.id)``. Returns the run,
    reloaded.
    """
    return _run_control.resume(run)
