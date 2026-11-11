"""Web tools: web_search and web_fetch (SPEC 8.4)."""

from .fetch import WEB_FETCH
from .search import WEB_SEARCH


def web_tools() -> tuple:
    return (WEB_SEARCH, WEB_FETCH)
