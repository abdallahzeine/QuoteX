"""What memory goes into the prompt (SPEC 11.2). Contract stub."""

from dataclasses import dataclass
from typing import Iterable

from agent.models import MemoryItem


@dataclass(frozen=True)
class PromptMemory:
    pinned: tuple[MemoryItem, ...] = ()  # in full, newest first
    index_titles: tuple[str, ...] = ()  # titles of other enabled items

    def render(self) -> str:
        """The memory system part: a heading, each pinned item as ``- [kind] title: content``,
        then ``Other notes (use memory_search): title; title; ...``. Empty string when
        both are empty."""
        raise NotImplementedError


def select_for_prompt(items: Iterable[MemoryItem], *, pinned_chars: int | None = None,
                      index_titles: int | None = None) -> PromptMemory:
    """From enabled, visible ``items``: pinned ones newest first (by ``updated_at``) while
    their title and content fit in ``pinned_chars`` (default 4,000); a pinned item that
    does not fit goes to the index instead. Then the titles of up to ``index_titles``
    (default 50) other items, newest first. Defaults come from ``agent_conf.MEMORY``."""
    raise NotImplementedError
