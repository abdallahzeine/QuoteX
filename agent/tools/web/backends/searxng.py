"""SearXNG backend (base URL of a self-hosted instance). Contract stub."""

import httpx

from agent.tools.web.search import SearchHit


class SearxngBackend:
    """SearchBackend over a SearXNG instance's JSON API."""

    def __init__(self, base_url: str, *, http_client: httpx.Client | None = None,
                 timeout_s: float = 10.0):
        """``base_url`` passes ``security.url_policy.check_connection_url`` (local
        instances over http are allowed). ``http_client`` is the test seam."""
        raise NotImplementedError

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        """GET ``<base_url>/search?q=...&format=json``; ``results[]`` (title, url,
        content) mapped to hits, first ``max_results``. Errors become SearchError (a 403
        usually means the instance has the JSON format disabled; say so)."""
        raise NotImplementedError
