"""Memory store protocol and the keyword store (SPEC 11.4).

Visibility: a user sees their own ``user`` items and every ``workspace`` item; only
``enabled`` items are used for search and the prompt.
"""

from heapq import nlargest
from typing import Protocol, runtime_checkable

from django.db.models import Q, QuerySet
from django.utils.module_loading import import_string

from agent.conf import agent_conf
from agent.memory.selection import PromptMemory, select_for_prompt
from agent.models import MemoryItem


@runtime_checkable
class MemoryStore(Protocol):
    def search(self, user, query: str, limit: int = 8) -> list[MemoryItem]: ...

    def for_prompt(self, user) -> PromptMemory: ...


def visible_items(user) -> QuerySet:
    """Enabled items the user may read: own ``user`` items and all ``workspace`` items."""
    return MemoryItem.objects.filter(enabled=True).filter(
        Q(scope='workspace') | Q(scope='user', owner=user))


class KeywordMemoryStore:
    """Splits the query into lower-case words; each word found in the title scores 3,
    each found in the content scores 1; items scoring 0 are left out; ties go to the most
    recently updated, then descending primary key. Repeated lower-case words are
    deduplicated so repetition cannot reweight matches. Matching is case-insensitive
    substring matching (punctuation is not stripped)."""

    def search(self, user, query: str, limit: int = 8) -> list[MemoryItem]:
        words = set(query.lower().split())
        if not words or limit <= 0:
            return []
        def ranked():
            for row in visible_items(user).iterator():
                title, content = row.title.lower(), row.content.lower()
                score = sum(3 * (word in title) + (word in content) for word in words)
                if score:
                    yield score, row.updated_at, row.pk, row
        return [entry[3] for entry in nlargest(limit, ranked(), key=lambda entry: entry[:3])]

    def for_prompt(self, user) -> PromptMemory:
        """``selection.select_for_prompt(visible_items(user))``."""
        return select_for_prompt(visible_items(user))


def get_store() -> MemoryStore:
    """An instance of the class named by ``agent_conf.MEMORY_STORE`` (dotted path)."""
    return import_string(agent_conf.MEMORY_STORE)()
