"""Transactional implementations of user message submission and run resumption."""

from django.db import IntegrityError, transaction

from agent.llm.types import TextBlock
from agent.models import Conversation, Run
from agent.models.choices import ACTIVE_RUN_STATUSES
from agent.runtime import dispatcher, executor
from agent.runtime._messages import append
from agent.runtime.events import EventWriter


def _active_error(error):
    from agent.runtime.runs import RunActive

    detail = str(error)
    if ('agent_one_active_run_per_conversation' in detail
            or 'UNIQUE constraint failed: agent_run.conversation_id' in detail):
        raise RunActive('This conversation already has an active run.') from error
    raise error


def _check_active(conversation):
    from agent.runtime.runs import RunActive

    if conversation.runs.filter(status__in=ACTIVE_RUN_STATUSES).exists():
        raise RunActive('This conversation already has an active run.')


def send_message(conversation, text):
    from agent.runtime.runs import InvalidMessage, usable_connection

    try:
        with transaction.atomic():
            conversation = Conversation.objects.select_for_update().get(pk=conversation.pk)
            text = text.strip()
            if not text:
                raise InvalidMessage('Message text cannot be empty.')
            usable_connection(conversation)
            _check_active(conversation)
            dispatcher.close_gaps(conversation)
            first = not conversation.messages.exists()
            append(conversation, 'user', [TextBlock(text)])
            if first and not conversation.title:
                conversation.title = text[:Conversation.TITLE_LENGTH]
                conversation.save(update_fields=['title'])
            run = Run.objects.create(conversation=conversation)
            transaction.on_commit(lambda: executor.submit(run.id))
        return run
    except IntegrityError as error:
        _active_error(error)


def resume(run):
    from agent.runtime.loop import RESUMABLE_STATUSES
    from agent.runtime.runs import NotResumable, usable_connection

    try:
        with transaction.atomic():
            conversation = Conversation.objects.select_for_update().get(pk=run.conversation_id)
            run = Run.objects.select_for_update().get(pk=run.pk)
            latest = conversation.runs.order_by('-created_at', '-id').values_list('pk', flat=True).first()
            if run.status not in RESUMABLE_STATUSES or latest != run.pk:
                raise NotResumable('Only the latest failed or interrupted run can be resumed.')
            usable_connection(conversation)
            _check_active(conversation)
            dispatcher.close_gaps(conversation)
            changed = Run.objects.filter(pk=run.pk, status=run.status).update(
                status='queued', error='', finished_at=None, cancel_requested=False,
                steps=0, active_seconds=0, active_since=None)
            if not changed:
                raise NotResumable('The run changed while it was being resumed.')
            EventWriter(run.id).status('queued')
            transaction.on_commit(lambda: executor.submit(run.id))
            run.refresh_from_db()
        return run
    except IntegrityError as error:
        _active_error(error)
