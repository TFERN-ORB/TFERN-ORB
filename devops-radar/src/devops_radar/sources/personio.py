"""Personio job pages publish an XML feed at https://SUB.jobs.personio.(de|com)/xml.
Brand config: `ats: personio`, `url: https://SUB.jobs.personio.com`."""
from __future__ import annotations

from typing import Any, Optional

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.feedutil import parse_xml, text
from devops_radar.sources.http import PoliteSession


def fetch(session: PoliteSession, url: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    root = parse_xml(session.request("GET", url.rstrip("/") + "/xml?language=en").text)
    out = []
    for p in root.iter("position"):
        desc = "\n\n".join(f"{text(d, 'name')}\n{text(d, 'value')}" for d in p.iter("jobDescription"))
        out.append({"id": text(p, "id"), "name": text(p, "name"), "office": text(p, "office"),
                    "additionalOffices": [o.text or "" for o in p.iter("office")][1:],
                    "department": text(p, "department"), "employmentType": text(p, "employmentType"),
                    "schedule": text(p, "schedule"), "createdAt": text(p, "createdAt"),
                    "occupationCategory": text(p, "occupationCategory"),
                    "applyUrl": text(p, "applyUrl") or f"{url.rstrip('/')}/job/{text(p, 'id')}",
                    "description": desc})
    return out


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    return raw["name"], raw["office"] or None


def to_job(raw: dict[str, Any], employer: str, sector: str) -> Job:
    loc = " | ".join(dict.fromkeys(filter(None, [raw["office"], *raw.get("additionalOffices", [])])))
    desc = html_to_text(raw.get("description"))
    _, is_london, uk_remote = location_flags(loc)
    return Job(
        source="personio", source_job_id=raw["id"], url=raw["applyUrl"], apply_url=raw["applyUrl"],
        employer=employer, title=raw["name"], description_text=desc, location_raw=loc,
        is_london=is_london, is_uk_remote=uk_remote, work_pattern=work_pattern(loc, desc[:1500]),
        sector=sector, is_target_brand=True, status="live",
        contract_type=None if raw.get("employmentType") in ("", "permanent") else raw["employmentType"],
        posted_at=parse_dt(raw.get("createdAt")),
        raw_json={k: v for k, v in raw.items() if k != "description"},
    )
