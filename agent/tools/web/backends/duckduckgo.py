"""Lazy, best-effort DuckDuckGo search through DDGS."""
from agent.tools.web.search import SearchHit, SearchError
from ._http import map_hits


class DuckDuckGoBackend:
    def __init__(self, *, timeout_s: float = 10.0):
        self.timeout = timeout_s

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        try:
            from ddgs import DDGS
            from ddgs.exceptions import DDGSException
            rows = DDGS(timeout=self.timeout).text(query, max_results=max_results, backend="duckduckgo")
            return map_hits(rows, max_results, "body", "href")
        except ImportError as error:
            raise SearchError("DuckDuckGo search dependency is unavailable.") from error
        except (DDGSException, RuntimeError, ValueError, OSError) as error:
            raise SearchError("DuckDuckGo search is unavailable; try again later or configure another backend.") from error
