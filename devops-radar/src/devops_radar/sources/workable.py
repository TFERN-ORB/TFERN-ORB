"""Workable public widget API: apply.workable.com/api/v1/widget/accounts/{slug}?details=true."""
from __future__ import annotations

from typing import Any, Optional

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession


def fetch(session: PoliteSession, slug: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    return session.get_json(
        f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true").get("jobs", [])


def _loc(raw: dict[str, Any]) -> str:
    locs = raw.get("locations") or [{"city": raw.get("city"), "country": raw.get("country")}]
    return " | ".join(dict.fromkeys(", ".join(filter(None, [l.get("city"), l.get("country")]))
                                    for l in locs if l.get("city") or l.get("country")))


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    return raw["title"], _loc(raw) or None


def to_job(raw: dict[str, Any], employer: str, sector: str) -> Job:
    loc = _loc(raw)
    desc = html_to_text(raw.get("description"))
    _, is_london, uk_remote = location_flags(loc)
    pattern = "remote" if raw.get("telecommuting") else work_pattern(loc, desc[:1500])
    if pattern == "remote" and "united kingdom" in loc.lower():
        uk_remote = True
    et = raw.get("employment_type")
    return Job(
        source="workable", source_job_id=raw.get("shortcode"), url=raw["url"],
        apply_url=raw.get("application_url"), employer=employer, title=raw["title"].strip(),
        description_text=desc, location_raw=loc, is_london=is_london, is_uk_remote=uk_remote,
        work_pattern=pattern, sector=sector, is_target_brand=True, status="live",
        contract_type=None if et in (None, "", "Full-time") else et,
        posted_at=parse_dt(raw.get("published_on")),
        raw_json={k: v for k, v in raw.items() if k != "description"},
    )
