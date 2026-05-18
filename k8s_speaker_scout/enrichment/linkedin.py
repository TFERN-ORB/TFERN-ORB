from __future__ import annotations

import re
from urllib.parse import quote_plus


_PROFILE_RE = re.compile(r'linkedin\.com/in/([\w\-]+)', re.IGNORECASE)


def extract_linkedin(text: str) -> str | None:
    m = _PROFILE_RE.search(text)
    if m:
        return f"https://www.linkedin.com/in/{m.group(1)}"
    return None


def search_url(name: str, company: str = "") -> str:
    """Returns a LinkedIn people-search URL for manual follow-up."""
    query = quote_plus(f"{name} {company} kubernetes".strip())
    return f"search:https://www.linkedin.com/search/results/people/?keywords={query}"
