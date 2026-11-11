"""Scoped persistence for memory tools; management may also edit disabled notes."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from agent.conf import agent_conf
from agent.memory import store
from agent.models import MemoryItem
from agent.security.redact import contains_secret
from agent.tools.base import ObjectRef, ToolResult

SECRET_REFUSED = ("Not saved: this looks like a password, key or token. Never store "
                  "secrets in memory.")


def record(row):
    return {name: getattr(row, name) for name in
            ('id', 'scope', 'kind', 'title', 'content', 'pinned')}


def result(rows, summary):
    return ToolResult([record(row) for row in rows], summary=summary,
                      refs=tuple(ObjectRef('memory', row.pk, row.title, '/agent/settings/')
                                 for row in rows))


@transaction.atomic
def search(ctx, args):
    """Recheck store IDs against current visibility before returning or tracking.

    Replaceable stores may return stale snapshots. Reload current scoped records and
    increment persisted counts with F(), never snapshot values or updated_at (which
    would change ranking). Duplicated store results count as one use.
    """
    limit = args.get('limit', agent_conf.MEMORY['search_limit'])
    matches = store.get_store().search(ctx.user, args['query'], limit)
    ids = list(dict.fromkeys(row.pk for row in matches))[:limit]
    rows = {row.pk: row for row in store.visible_items(ctx.user).filter(pk__in=ids)}
    selected = [rows[pk] for pk in ids if pk in rows]
    store.visible_items(ctx.user).filter(pk__in=rows).update(
        use_count=F('use_count') + 1, last_used_at=timezone.now())
    return result(selected, f'Found {len(selected)} memory notes.')


def _validate(row):
    if contains_secret(row.title + '\n' + row.content):
        return ToolResult.error(SECRET_REFUSED)
    limits = agent_conf.MEMORY
    if (len(row.title) > limits['title_max_chars'] or
            len(row.content) > limits['content_max_chars']):
        return ToolResult.error('Memory title or content exceeds the configured limit.')
    try:
        row.full_clean()
    except ValidationError:
        return ToolResult.error('Invalid memory fields.')
    return None


def _writable(ctx, pk):
    # Filter before loading: staff authority never extends to other private notes.
    visible = MemoryItem.objects.filter(
        Q(scope='workspace') | Q(scope='user', owner=ctx.user))
    row = visible.select_for_update().filter(pk=pk).first()
    if row is None:
        return None, ToolResult.error('Memory note not found.')
    if row.scope == 'workspace' and not ctx.user.is_staff:
        return None, ToolResult.error('Only staff can manage workspace memory.')
    return row, None


@transaction.atomic
def save(ctx, args):
    scope = args.get('scope', 'user')
    if scope == 'workspace' and not ctx.user.is_staff:
        return ToolResult.error('Only staff can manage workspace memory.')
    row = MemoryItem(scope=scope, owner=ctx.user if scope == 'user' else None,
                     title=args['title'], content=args['content'], kind=args['kind'],
                     pinned=args.get('pinned', False), source='agent',
                     source_conversation_id=ctx.conversation_id)
    error = _validate(row)
    if error is not None:
        return error
    row.save()
    return result([row], 'Saved memory note.')


@transaction.atomic
def update(ctx, args):
    row, error = _writable(ctx, args['memory_id'])
    if error is not None:
        return error
    changed = [key for key in ('title', 'content', 'kind', 'pinned') if key in args]
    for key in changed:
        setattr(row, key, args[key])
    row.source, row.source_conversation_id = 'agent', ctx.conversation_id
    error = _validate(row)  # Validate merged state before any persisted mutation.
    if error is not None:
        return error
    row.save(update_fields=changed + ['source', 'source_conversation', 'updated_at'])
    return result([row], 'Updated memory note.')


@transaction.atomic
def delete(ctx, args):
    row, error = _writable(ctx, args['memory_id'])
    if error is not None:
        return error
    response = result([row], 'Deleted memory note.')  # Capture ID before delete clears it.
    row.delete()
    return response
