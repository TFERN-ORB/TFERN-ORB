"""SmartRecruiters public postings API: api.smartrecruiters.com/v1/companies/{id}/postings.

The list has no description, so details are fetched only for jobs that pass the
location and title checks."""
from __future__ import annotations

from typing import Any, Callable, Optional

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession

API = "https://api.smartrecruiters.com/v1/companies"


def fetch(session: PoliteSession, slug: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    """All UK postings (country=gb), paged."""
    out: list[dict[str, Any]] = []
    offset = 0
    while True:
        d = session.get_json(f"{API}/{slug}/postings?country=gb&limit=100&offset={offset}")
        page = d.get("content", [])
        out += page
        offset += len(page)
        if not page or offset >= d.get("totalFound", 0) or offset >= 1000:
            return out


def detail(session: PoliteSession, slug: str, posting_id: str) -> dict[str, Any]:
    return session.get_json(f"{API}/{slug}/postings/{posting_id}")


def location_text(raw: dict[str, Any]) -> str:
    loc = raw.get("location") or {}
    parts = [loc.get("fullLocation") or ", ".join(filter(None, [loc.get("city"), loc.get("country", "").upper()]))]
    if loc.get("remote"):
        parts.append("Remote")
    if loc.get("hybrid"):
        parts.append("Hybrid")
    return " | ".join(p for p in parts if p)


def to_job(raw: dict[str, Any], employer: str, sector: str,
           get_detail: Optional[Callable[[str], dict[str, Any]]] = None) -> Job:
    full = get_detail(raw["id"]) if get_detail else raw
    sections = ((full.get("jobAd") or {}).get("sections") or {})
    desc = "\n\n".join(html_to_text(sections[k].get("text")) for k in
                       ("jobDescription", "qualifications", "additionalInformation", "companyDescription")
                       if sections.get(k))
    loc = location_text(raw)
    _, is_london, uk_remote = location_flags(loc)
    l = raw.get("location") or {}
    pattern = "hybrid" if l.get("hybrid") else "remote" if l.get("remote") else work_pattern(loc, desc[:1500])
    url = full.get("postingUrl") or f"https://jobs.smartrecruiters.com/{(raw.get('company') or {}).get('identifier', '')}/{raw['id']}"
    ctype = (raw.get("typeOfEmployment") or {}).get("label")
    return Job(
        source="smartrecruiters", source_job_id=str(raw["id"]), url=url,
        apply_url=full.get("applyUrl") or url, employer=employer, title=raw["name"].strip(),
        description_text=desc, location_raw=loc, is_london=is_london,
        is_uk_remote=uk_remote or (pattern == "remote" and (l.get("country") == "gb")),
        work_pattern=pattern, sector=sector, is_target_brand=True, status="live",
        contract_type=None if ctype in (None, "Full-time") else ctype,
        posted_at=parse_dt(raw.get("releasedDate")),
        raw_json={k: v for k, v in raw.items() if k != "customField"},
    )


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    return raw.get("name", ""), location_text(raw) or None
