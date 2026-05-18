from __future__ import annotations

import re


_EMAIL_RE = re.compile(r'[\w.\+\-]+@[\w\-]+\.[a-z]{2,}', re.IGNORECASE)
_TWITTER_RE = re.compile(r'(?:twitter\.com/|x\.com/|(?<!\w)@)([\w]{1,15})\b', re.IGNORECASE)


def extract_email(text: str) -> str | None:
    m = _EMAIL_RE.search(text)
    return m.group(0) if m else None


def extract_twitter(text: str) -> str | None:
    m = _TWITTER_RE.search(text)
    if m:
        handle = m.group(1)
        if handle.lower() not in {"http", "https", "www"}:
            return handle
    return None
