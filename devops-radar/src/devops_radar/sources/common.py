"""Helpers shared by the ATS sources."""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"</?(p|div|br|li|ul|ol|h\d|tr)[^>]*>", re.I)


def html_to_text(raw: str | None) -> str:
    if not raw:
        return ""
    s = html.unescape(raw)            # Greenhouse double-escapes its HTML
    s = _BLOCK.sub("\n", s)
    s = html.unescape(_TAG.sub(" ", s))
    s = re.sub(r"[ \t ]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n\n", s).strip()


# --- location -----------------------------------------------------------------
_UK = re.compile(
    r"\b(london|united kingdom|u\.k\.|uk|england|great britain|gb|britain|scotland|(?<!new south )wales|"
    r"manchester|edinburgh|bristol|leeds|birmingham|glasgow|brighton|cambridge|oxford)\b", re.I)
_LONDON = re.compile(r"\b(london|greater london)\b", re.I)
_REMOTE = re.compile(r"\b(remote|home[- ]based|work from home|anywhere)\b", re.I)
_EMEA = re.compile(r"\b(emea|europe)\b", re.I)


def location_flags(*parts: Optional[str]) -> tuple[bool, bool, bool]:
    """Return (is_uk, is_london, is_uk_remote) from free-text location strings."""
    text = " | ".join(p for p in parts if p)
    is_uk = bool(_UK.search(text))
    is_london = bool(_LONDON.search(text))
    remote = bool(_REMOTE.search(text))
    is_uk_remote = remote and is_uk
    return is_uk, is_london, is_uk_remote


def is_relevant_location(*parts: Optional[str]) -> bool:
    """London, UK-remote, or anywhere in the UK (rule filter tightens later). EMEA-remote kept
    only if a UK place is also named."""
    is_uk, is_london, uk_remote = location_flags(*parts)
    return is_london or uk_remote or is_uk


def work_pattern(*parts: Optional[str]) -> str:
    text = " ".join(p for p in parts if p).lower()
    if "hybrid" in text:
        return "hybrid"
    if re.search(r"\b(remote|home[- ]based)\b", text):
        return "remote"
    if re.search(r"\b(on[- ]?site|in[- ]office|office[- ]based)\b", text):
        return "onsite"
    return "unknown"


# --- title relevance ------------------------------------------------------------
def title_in_family(title: str, family: Iterable[str]) -> bool:
    """True if any family stem starts a word run in the title ("account manag" matches
    "Senior Account Manager" and "Account Management Lead")."""
    t = " " + re.sub(r"[^a-z0-9]+", " ", title.lower()) + " "
    return any(" " + k.lower() in t for k in family)


# --- dates ----------------------------------------------------------------------
def parse_dt(value: Any) -> Optional[datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):            # Lever: epoch ms
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).replace(microsecond=0)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0)


# --- pay --------------------------------------------------------------------------
ANNUAL_FACTOR = {"annual": 1, "monthly": 12, "daily": 220, "hourly": 1950}  # 1950 = 37.5h x 52


def annualise(value: Any, period: Optional[str]) -> Optional[int]:
    """Convert a pay figure to an annual whole number (spec 5.2)."""
    if value in (None, ""):
        return None
    return int(round(float(value) * ANNUAL_FACTOR.get(period or "annual", 1)))
