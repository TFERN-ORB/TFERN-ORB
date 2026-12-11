"""Oracle Recruiting Cloud candidate-experience REST API.
Brand config: `ats: oracle`, `url: https://HOST/hcmUI/CandidateExperience/en/sites/CX_1`."""
from __future__ import annotations

import re
from typing import Any, Callable, Optional
from urllib.parse import quote, urlsplit

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession
from devops_radar.sources.workday import SEARCH_TERMS

PAGE = 25
MAX_PAGES = 4
_PATTERN = {"ORA_HYBRID": "hybrid", "ORA_REMOTE": "remote", "ORA_ON_SITE": "onsite"}


def parse_url(url: str) -> tuple[str, str]:
    u = urlsplit(url)
    m = re.search(r"/sites/([^/]+)", u.path)
    if not m:
        raise ValueError(f"Oracle url needs /sites/SITE: {url}")
    return f"{u.scheme}://{u.netloc}", m.group(1)


def _q(finder: str) -> str:
    return quote(finder, safe=";=,")


def fetch(session: PoliteSession, url: str, region: Optional[str] = None,
          terms: list[str] | None = None) -> list[dict[str, Any]]:
    host, site = parse_url(url)
    seen: dict[str, dict[str, Any]] = {}
    for term in terms or SEARCH_TERMS:
        for page in range(MAX_PAGES):
            finder = f'findReqs;siteNumber={site},keyword="{term}",limit={PAGE},offset={page * PAGE}'
            d = session.get_json(f"{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
                                 f"?onlyData=true&expand=requisitionList&finder={_q(finder)}")
            items = d.get("items") or [{}]
            reqs = items[0].get("requisitionList") or []
            for r in reqs:
                seen.setdefault(r["Id"], r)
            if len(reqs) < PAGE:
                break
    return list(seen.values())


def detail(session: PoliteSession, url: str, req_id: str) -> dict[str, Any]:
    host, site = parse_url(url)
    finder = f'ById;Id="{req_id}",siteNumber={site}'
    d = session.get_json(f"{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
                         f"?expand=all&onlyData=true&finder={_q(finder)}")
    return (d.get("items") or [{}])[0]


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    loc = raw.get("PrimaryLocation") or ""
    if raw.get("PrimaryLocationCountry") == "GB" and "kingdom" not in loc.lower():
        loc += " | United Kingdom"
    return raw["Title"], loc or None


def to_job(raw: dict[str, Any], employer: str, sector: str,
           get_detail: Optional[Callable[[str], dict[str, Any]]] = None, board_url: str = "") -> Job:
    full = get_detail(raw["Id"]) if get_detail else {}
    places = [", ".join(filter(None, [w.get("TownOrCity"), w.get("Country")]))
              for w in full.get("workLocation") or []]
    loc = " | ".join(dict.fromkeys(p for p in places + [list_fields(raw)[1] or ""] if p))
    desc = html_to_text("".join(full.get(k) or "" for k in (
        "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))) \
        or raw.get("ShortDescriptionStr", "")
    _, is_london, uk_remote = location_flags(loc)
    pattern = _PATTERN.get(raw.get("WorkplaceTypeCode") or full.get("WorkplaceTypeCode") or "") \
        or work_pattern(loc, desc[:1500])
    end = parse_dt(full.get("ExternalPostedEndDate"))
    url = f"{board_url.rstrip('/')}/job/{raw['Id']}" if board_url else raw["Id"]
    sched = full.get("JobSchedule")
    return Job(
        source="oracle", source_job_id=raw["Id"], url=url, apply_url=url, employer=employer,
        title=raw["Title"].strip(), description_text=desc, location_raw=loc, is_london=is_london,
        is_uk_remote=uk_remote or (pattern == "remote" and raw.get("PrimaryLocationCountry") == "GB"),
        work_pattern=pattern, sector=sector, is_target_brand=True, status="live",
        contract_type=None if sched in (None, "Full time") else sched,
        posted_at=parse_dt(full.get("ExternalPostedStartDate") or raw.get("PostedDate")),
        closing_date=end.date() if end else None,
        raw_json={"list": raw, "detail": {k: v for k, v in full.items() if not str(k).endswith("Str")}},
    )
