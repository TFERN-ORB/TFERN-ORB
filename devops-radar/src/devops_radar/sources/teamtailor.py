"""Teamtailor career sites publish every open job as RSS at {careers site}/jobs.rss.
Brand config: `ats: teamtailor`, `url: https://careers.example.com`."""
from __future__ import annotations

from typing import Any, Optional

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, work_pattern
from devops_radar.sources.feedutil import parse_xml, rfc822, strip_ns, text
from devops_radar.sources.http import PoliteSession


def fetch(session: PoliteSession, url: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    root = strip_ns(parse_xml(session.request("GET", url.rstrip("/") + "/jobs.rss").text))
    out = []
    for item in root.iter("item"):
        locs = [", ".join(filter(None, [text(l, "city"), text(l, "country")]))
                for l in item.iter("location")]
        out.append({"title": text(item, "title"), "link": text(item, "link"),
                    "guid": text(item, "guid"), "pubDate": text(item, "pubDate"),
                    "remoteStatus": text(item, "remoteStatus"), "department": text(item, "department"),
                    "locations": [l for l in locs if l], "description": text(item, "description")})
    return out


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    return raw["title"], " | ".join(raw["locations"]) or None


def to_job(raw: dict[str, Any], employer: str, sector: str) -> Job:
    loc = " | ".join(raw["locations"])
    desc = html_to_text(raw.get("description"))
    _, is_london, uk_remote = location_flags(loc)
    rs = (raw.get("remoteStatus") or "").lower()
    pattern = {"hybrid": "hybrid", "fully": "remote", "remote": "remote", "none": "onsite"}.get(rs) \
        or work_pattern(loc, desc[:1500])
    if pattern == "remote" and "united kingdom" in loc.lower():
        uk_remote = True
    return Job(source="teamtailor", source_job_id=raw.get("guid") or raw["link"], url=raw["link"],
               apply_url=raw["link"], employer=employer, title=raw["title"], description_text=desc,
               location_raw=loc, is_london=is_london, is_uk_remote=uk_remote, work_pattern=pattern,
               sector=sector, is_target_brand=True, status="live", posted_at=rfc822(raw.get("pubDate", "")),
               raw_json={k: v for k, v in raw.items() if k != "description"})
