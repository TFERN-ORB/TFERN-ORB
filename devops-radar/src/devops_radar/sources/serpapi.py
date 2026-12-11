"""SerpApi Google search (https://serpapi.com), used by the X-ray source.

The key goes in `params` only, never in a URL string, so it cannot reach logs or the
committed runs table. `account()` is free (it does not use a search); `search()` uses one.

Free plan: 250 searches a month, renewing on the account's own date (not the 1st).
Google returns at most 10 results a page whatever `num` says, so we ask for one page.
"""
from __future__ import annotations

import os
from typing import Any, Optional

from devops_radar.sources.http import PoliteSession

SEARCH = "https://serpapi.com/search.json"
ACCOUNT = "https://serpapi.com/account.json"


def _key() -> str:
    return os.environ["SERPAPI_KEY"]


def account(session: PoliteSession) -> dict[str, Any]:
    """Plan and usage. Keys used: total_searches_left, plan_renewal_date, searches_per_month."""
    d = session.get_json(ACCOUNT, params={"api_key": _key()})
    if d.get("error"):
        raise RuntimeError(f"SerpApi account: {d['error']}")
    return {k: d.get(k) for k in ("plan_name", "searches_per_month", "total_searches_left",
                                   "this_month_usage", "plan_renewal_date")}


def search(session: PoliteSession, q: str, tbs: Optional[str] = None) -> list[dict[str, Any]]:
    """One Google search (one unit of quota). Returns the organic results."""
    params: dict[str, Any] = {"engine": "google", "q": q, "gl": "uk", "hl": "en",
                              "google_domain": "google.co.uk", "api_key": _key()}
    if tbs:
        params["tbs"] = tbs
    d = session.get_json(SEARCH, params=params)
    if d.get("error"):
        # "Google hasn't returned any results for this query." is not a failure.
        if "hasn't returned any results" in d["error"]:
            return []
        raise RuntimeError(f"SerpApi: {d['error']}")
    return d.get("organic_results") or []
