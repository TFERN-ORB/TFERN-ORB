"""SAP SuccessFactors career sites (Career Site Builder): RSS at {site}/services/rss/job/.

Each feed carries ~20 postings. Some sites honour `keywords`, others ignore it, and the
HTML search differs from site to site. So this reader is PARTIAL: run daily, it
catches new postings as they appear, but a job dropping off the feed does not mean it has
closed (liveness is left to the phase 9 checker).
Brand config: `ats: successfactors`, `url: https://careers.example.com`."""
from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import quote_plus, urlsplit, urlunsplit

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, work_pattern
from devops_radar.sources.feedutil import parse_xml, rfc822, text
from devops_radar.sources.http import PoliteSession
from devops_radar.sources.workday import SEARCH_TERMS

PARTIAL = True  # feed is not the whole board: never close jobs for being absent


def split_title(raw_title: str) -> tuple[str, str]:
    """'Role (London, , GB)' -> ('Role', 'London, , GB'); copes with nested brackets
    like 'Client Advisor (Brussels (Capital), , BE)'."""
    t = raw_title.rstrip()
    if not t.endswith(")"):
        return t, ""
    depth = 0
    for i in range(len(t) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(t[i], 0)
        if depth == 0:
            return t[:i].rstrip(), t[i + 1:-1].strip()
    return t, ""


def _clean_link(link: str) -> str:
    u = urlsplit(link)
    return urlunsplit((u.scheme, u.netloc, u.path, "", ""))


def fetch(session: PoliteSession, url: str, region: Optional[str] = None,
          terms: list[str] | None = None) -> list[dict[str, Any]]:
    """Newest-postings feed plus one feed per search term, merged. Some sites honour the
    keywords (Hero Group), others ignore them (Burberry); merging covers both."""
    base = f"{url.rstrip('/')}/services/rss/job/?locale=en_GB"
    feeds = [base] + [f"{base}&keywords={quote_plus(t)}" for t in (terms or SEARCH_TERMS)]
    seen: dict[str, dict[str, Any]] = {}
    for feed in feeds:
        root = parse_xml(session.request("GET", feed).text)
        for item in root.iter("item"):
            title, loc = split_title(text(item, "title"))
            link = _clean_link(text(item, "link"))
            seen.setdefault(link, {"title": title, "location": loc, "link": link,
                                   "pubDate": text(item, "pubDate"),
                                   "description": text(item, "description")})
    return list(seen.values())


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    # "London, GB" / "London, LND, GB, W1" — expand the country code so UK checks work
    loc = re.sub(r"\bGB\b", "United Kingdom", raw["location"])
    return raw["title"], loc or None


def to_job(raw: dict[str, Any], employer: str, sector: str) -> Job:
    loc = list_fields(raw)[1] or ""
    desc = html_to_text(raw.get("description"))
    _, is_london, uk_remote = location_flags(loc)
    return Job(source="successfactors", source_job_id=raw["link"].rstrip("/").rsplit("/", 1)[-1],
               url=raw["link"], apply_url=raw["link"], employer=employer, title=raw["title"],
               description_text=desc, location_raw=loc, is_london=is_london, is_uk_remote=uk_remote,
               work_pattern=work_pattern(loc, desc[:1500]), sector=sector, is_target_brand=True,
               status="live", posted_at=rfc822(raw.get("pubDate", "")),
               raw_json={k: v for k, v in raw.items() if k != "description"})
