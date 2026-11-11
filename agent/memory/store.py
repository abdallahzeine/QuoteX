"""Memory store protocol and the keyword store (SPEC 11.4). Contract stub.

Visibility: a user sees their own ``user`` items and every ``workspace`` item; only
``enabled`` items are used for search and the prompt.
"""

from typing import Protocol, runtime_checkable

from django.db.models import QuerySet

from agent.memory.selection import PromptMemory
from agent.models import MemoryItem


@runtime_checkable
class MemoryStore(Protocol):
    def search(self, user, query: str, limit: int = 8) -> list[MemoryItem]: ...

    def for_prompt(self, user) -> PromptMemory: ...


def visible_items(user) -> QuerySet:
    """Enabled items the user may read: own ``user`` items and all ``workspace`` items."""
    raise NotImplementedError


class KeywordMemoryStore:
    """Splits the query into lower-case words; each word found in the title scores 3,
    each found in the content scores 1; items scoring 0 are left out; ties go to the most
    recently updated. Matching is case-insensitive substring matching."""

    def search(self, user, query: str, limit: int = 8) -> list[MemoryItem]:
        raise NotImplementedError

    def for_prompt(self, user) -> PromptMemory:
        """``selection.select_for_prompt(visible_items(user))``."""
        raise NotImplementedError


def get_store() -> MemoryStore:
    """An instance of the class named by ``agent_conf.MEMORY_STORE`` (dotted path)."""
    raise NotImplementedError
