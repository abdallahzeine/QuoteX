"""Brave Search API backend; key sent only in its subscription header."""
import httpx
from agent.tools.web.search import SearchHit, SearchError
from agent.security.redact import MASK
from ._http import search_json, map_hits

ENDPOINT = "https://api.search.brave.com/res/v1/web/search"


class BraveBackend:
    def __init__(self, api_key: str, *, http_client: httpx.Client | None = None,
                 timeout_s: float = 10.0):
        self.api_key, self.client, self.timeout = api_key, http_client, timeout_s

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        data = search_json(self.client, ENDPOINT, params={"q": query, "count": min(max_results, 20)},
                           headers={"X-Subscription-Token": self.api_key},
                           timeout=self.timeout, kind="Brave")
        web = data.get("web", {})
        if not isinstance(web, dict):
            raise SearchError("Brave returned invalid web results.")
        hits = map_hits(web.get("results", []), max_results, "description")
        if not self.api_key:
            return hits
        return [SearchHit(hit.title.replace(self.api_key, MASK), hit.url.replace(self.api_key, MASK),
                          hit.snippet.replace(self.api_key, MASK)) for hit in hits]
