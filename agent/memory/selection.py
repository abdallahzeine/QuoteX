"""What memory goes into the prompt (SPEC 11.2).

Budgets count Unicode characters in title + content only, not kind labels, headings,
separators or other rendering overhead. Contents are never split to fit a budget.
"""

from dataclasses import dataclass
from typing import Iterable

from django.db.models import QuerySet

from agent.conf import agent_conf
from agent.models import MemoryItem


@dataclass(frozen=True)
class PromptMemory:
    pinned: tuple[MemoryItem, ...] = ()  # in full, newest first
    index_titles: tuple[str, ...] = ()  # titles of other enabled items

    def render(self) -> str:
        """The memory system part: a heading, each pinned item as ``- [kind] title: content``,
        then ``Other notes (use memory_search): title; title; ...``. Empty string when
        both are empty."""
        if not self.pinned and not self.index_titles:
            return ''
        lines = ['Memory notes:']
        lines.extend(f'- [{row.kind}] {row.title}: {row.content}' for row in self.pinned)
        if self.index_titles:
            lines.append('Other notes (use memory_search): ' + '; '.join(self.index_titles))
        return '\n'.join(lines)


def select_for_prompt(items: Iterable[MemoryItem], *, pinned_chars: int | None = None,
                      index_titles: int | None = None) -> PromptMemory:
    """From enabled, visible ``items``: pinned ones newest first (by ``updated_at``) while
    their title and content fit in ``pinned_chars`` (default 4,000); a pinned item that
    does not fit goes to the index instead; continue fitting smaller older pins.
    Then the titles of up to ``index_titles`` (default 50) unselected items, newest
    first. Equal timestamps sort by descending primary key. Explicit zero disables
    either budget; defaults come from ``agent_conf.MEMORY``.

    Callers must supply visible items. For QuerySets only pin contents are loaded;
    the index fetches a bounded title-only slice, never other note bodies.
    """
    config = agent_conf.MEMORY
    budget = max(0, config['prompt_pinned_chars'] if pinned_chars is None else pinned_chars)
    count = max(0, config['prompt_index_titles'] if index_titles is None else index_titles)
    if isinstance(items, QuerySet):
        rows = items.filter(enabled=True).order_by('-updated_at', '-pk')
        pins = rows.filter(pinned=True).iterator() if budget else ()
    else:
        rows = sorted((row for row in items if row.enabled),
                      key=lambda row: (row.updated_at, row.pk), reverse=True)
        pins = (row for row in rows if row.pinned) if budget else ()
    selected = []
    for row in pins:
        size = len(row.title) + len(row.content)
        if size <= budget:
            selected.append(row)
            budget -= size
        if budget == 0:
            break
    ids = {row.pk for row in selected}
    if isinstance(rows, QuerySet):
        titles = rows.exclude(pk__in=ids).values_list('title', flat=True)[:count]
    else:
        titles = [row.title for row in rows if row.pk not in ids][:count]
    return PromptMemory(tuple(selected), tuple(titles))
