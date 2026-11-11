"""Shared HTTP search response handling; never expose upstream bodies or exceptions."""
from contextlib import nullcontext

import httpx

from agent.tools.web.search import SearchError, SearchHit


def search_json(client, url, *, params, headers=None, timeout, kind):
    context = nullcontext(client) if client is not None else httpx.Client(trust_env=False)
    try:
        with context as http:
            response = http.get(url, params=params, headers=headers, timeout=timeout,
                                follow_redirects=False)
            try:
                if kind == "Brave" and response.status_code in (401, 403):
                    raise SearchError("Brave refused the API key; check the configured key.")
                if kind == "SearXNG" and response.status_code == 403:
                    raise SearchError("SearXNG refused JSON search; enable the JSON format on the instance.")
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise ValueError("Expected object")
                return payload
            finally:
                response.close()
    except (httpx.HTTPError, ValueError) as error:
        raise SearchError(f"{kind} search failed; check service availability and configuration.") from error


def map_hits(rows, count, snippet, url="url"):
    if not isinstance(rows, list):
        raise SearchError("Search returned an invalid result list.")
    hits = []
    for row in rows[:count]:
        if not isinstance(row, dict) or not isinstance(row.get(url), str):
            raise SearchError("Search returned an invalid result.")
        hits.append(SearchHit(str(row.get("title") or ""), row[url], str(row.get(snippet) or "")))
    return hits
