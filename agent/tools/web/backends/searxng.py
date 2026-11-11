"""Staff-configured SearXNG connection; local instances are supported."""
import httpx
from urllib.parse import urlsplit
from agent.security.url_policy import check_connection_url, UrlPolicyError
from agent.tools.web.search import SearchHit
from ._http import search_json, map_hits


class SearxngBackend:
    def __init__(self, base_url: str, *, http_client: httpx.Client | None = None,
                 timeout_s: float = 10.0):
        # Syntax validation is pure; connection policy/DNS runs immediately before I/O.
        try:
            parts = urlsplit(base_url)
            port = parts.port
            if (parts.scheme not in ("http", "https") or not parts.hostname or port == 0
                    or parts.username is not None or parts.password is not None
                    or any(c.isspace() for c in parts.netloc) or "\\" in base_url):
                raise ValueError("Invalid search URL")
        except ValueError as error:
            raise UrlPolicyError("Invalid SearXNG connection URL.") from error
        self.base_url, self.client, self.timeout = base_url, http_client, timeout_s

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        try:
            base = check_connection_url(self.base_url).rstrip("/")
        except UrlPolicyError as error:
            from agent.tools.web.search import SearchError
            raise SearchError("SearXNG connection URL refused; check its configuration.") from error
        data = search_json(self.client, base + "/search", params={"q": query, "format": "json"},
                           timeout=self.timeout, kind="SearXNG")
        return map_hits(data.get("results", []), max_results, "content")
