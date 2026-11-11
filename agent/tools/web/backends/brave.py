"""Brave Search API backend (API key). Contract stub."""

import httpx

from agent.tools.web.search import SearchHit

ENDPOINT = "https://api.search.brave.com/res/v1/web/search"


class BraveBackend:
    """SearchBackend over the Brave Search API."""

    def __init__(self, api_key: str, *, http_client: httpx.Client | None = None,
                 timeout_s: float = 10.0):
        """``http_client`` is the test seam (an httpx.MockTransport client)."""
        raise NotImplementedError

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        """GET ENDPOINT with ``q`` and ``count`` and the ``X-Subscription-Token`` header;
        ``web.results[]`` (title, url, description) mapped to hits. HTTP errors and bad
        JSON become SearchError (401/403 say the key was refused)."""
        raise NotImplementedError
