"""Greenhouse job board API: boards-api.greenhouse.io (and the EU instance)."""
from __future__ import annotations

from typing import Any, Optional

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession

HOSTS = {None: "https://boards-api.greenhouse.io", "eu": "https://boards-api.eu.greenhouse.io"}


def fetch(session: PoliteSession, slug: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    data = session.get_json(f"{HOSTS[region]}/v1/boards/{slug}/jobs?content=true")
    return data.get("jobs", [])


def location_text(raw: dict[str, Any]) -> str:
    parts = [(raw.get("location") or {}).get("name", "")]
    parts += [o.get("location") or o.get("name") or "" for o in raw.get("offices") or []]
    return " | ".join(dict.fromkeys(p for p in parts if p))


def to_job(raw: dict[str, Any], employer: str, sector: str) -> Job:
    loc = location_text(raw)
    desc = html_to_text(raw.get("content"))
    _, is_london, uk_remote = location_flags(loc)
    deadline = raw.get("application_deadline")
    return Job(
        source="greenhouse", source_job_id=str(raw["id"]), url=raw["absolute_url"],
        apply_url=raw["absolute_url"], employer=employer, title=raw["title"].strip(),
        description_text=desc, location_raw=loc, is_london=is_london, is_uk_remote=uk_remote,
        work_pattern=work_pattern(loc, desc[:1500]), sector=sector, is_target_brand=True,
        status="live", posted_at=parse_dt(raw.get("first_published") or raw.get("updated_at")),
        closing_date=parse_dt(deadline).date() if deadline and parse_dt(deadline) else None,
        raw_json={k: v for k, v in raw.items() if k != "content"},
    )
