"""DuckDuckGo search through the ``ddgs`` package: no key, the default, best effort.
Contract stub."""

from agent.tools.web.search import SearchHit


class DuckDuckGoBackend:
    """SearchBackend over ddgs; no key."""

    def __init__(self, *, timeout_s: float = 10.0):
        raise NotImplementedError

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        """``ddgs.DDGS().text(query, max_results=...)`` mapped to hits (title, href, body).
        Library errors become SearchError."""
        raise NotImplementedError
