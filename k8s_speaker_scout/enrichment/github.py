from __future__ import annotations

import difflib
import logging
import re
import time

import requests

logger = logging.getLogger(__name__)

_PROFILE_RE = re.compile(r'github\.com/([\w\-]+)', re.IGNORECASE)
_CONFIDENCE_THRESHOLD = 0.80


def extract_github(text: str) -> tuple[str | None, float]:
    """Returns (url, confidence). Confidence is 1.0 if parsed directly from text."""
    m = _PROFILE_RE.search(text)
    if m:
        username = m.group(1)
        if username.lower() not in {"topics", "orgs", "explore", "trending"}:
            return f"https://github.com/{username}", 1.0
    return None, 0.0


def search_github(name: str, token: str = "") -> tuple[str | None, float]:
    """Search GitHub API for a user by name + UK location."""
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    query = f"{name} location:UK"
    try:
        resp = requests.get(
            "https://api.github.com/search/users",
            params={"q": query, "per_page": 5},
            headers=headers,
            timeout=10,
        )
        if resp.status_code == 403:
            logger.warning("GitHub rate limit hit")
            return None, 0.0
        resp.raise_for_status()
        items = resp.json().get("items", [])
    except Exception as exc:
        logger.warning("GitHub search failed: %s", exc)
        return None, 0.0

    name_tokens = name.lower().split()
    for item in items:
        login = item.get("login", "").lower()
        display = item.get("name") or ""
        display_lower = display.lower()

        ratio = difflib.SequenceMatcher(None, name.lower(), display_lower).ratio()
        if ratio >= _CONFIDENCE_THRESHOLD:
            return f"https://github.com/{item['login']}", ratio

        if all(t in login or t in display_lower for t in name_tokens):
            return f"https://github.com/{item['login']}", 0.82

    return None, 0.0
