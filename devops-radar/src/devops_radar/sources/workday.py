"""Workday candidate-experience API (the JSON behind *.myworkdayjobs.com).

Brand config: `ats: workday`, `url: https://TENANT.wdN.myworkdayjobs.com/SITE`.
Big employers list thousands of jobs, so instead of paging everything we run a handful
of keyword searches, keep UK titles in the role family, then fetch detail only for those.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from devops_radar.models import Job
from devops_radar.sources.common import html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession

SEARCH_TERMS = ["account manager", "account director", "client", "partnerships", "partner manager",
                "relationship manager", "customer success", "member relations"]
PAGE = 20          # Workday's maximum page size
MAX_PAGES = 5      # per search term
_MULTI = re.compile(r"^\d+ Locations?$", re.I)


def parse_url(url: str) -> tuple[str, str, str]:
    """https://TENANT.wdN.myworkdayjobs.com[/en-US]/SITE -> (base, tenant, site)."""
    u = urlparse(url)
    tenant = u.netloc.split(".")[0]
    parts = [p for p in u.path.split("/") if p and not re.fullmatch(r"[a-z]{2}-[A-Z]{2}", p)]
    if not parts:
        raise ValueError(f"Workday url needs a site: {url}")
    return f"{u.scheme}://{u.netloc}", tenant, parts[0]


def _api(url: str) -> str:
    base, tenant, site = parse_url(url)
    return f"{base}/wday/cxs/{tenant}/{site}"


def fetch(session: PoliteSession, url: str, region: Optional[str] = None,
          terms: list[str] | None = None) -> list[dict[str, Any]]:
    """Search postings; returns list entries (deduplicated by externalPath)."""
    api = _api(url)
    seen: dict[str, dict[str, Any]] = {}
    for term in terms or SEARCH_TERMS:
        for page in range(MAX_PAGES):
            d = session.post_json(f"{api}/jobs", {"appliedFacets": {}, "limit": PAGE,
                                                  "offset": page * PAGE, "searchText": term})
            posts = d.get("jobPostings") or []
            for p in posts:
                if p.get("externalPath"):
                    seen.setdefault(p["externalPath"], p)
            if len(posts) < PAGE or (page + 1) * PAGE >= (d.get("total") or 0):
                break
    return list(seen.values())


def detail(session: PoliteSession, url: str, external_path: str) -> dict[str, Any]:
    return session.get_json(f"{_api(url)}{external_path}")


def list_location_ok(raw: dict[str, Any], is_relevant: Callable[[str], bool]) -> bool:
    """True if the list entry may be UK. 'N Locations' is ambiguous: let detail decide."""
    loc = raw.get("locationsText") or ""
    return bool(_MULTI.match(loc)) or is_relevant(loc)


def location_text(info: dict[str, Any]) -> str:
    parts = [info.get("location") or ""] + list(info.get("additionalLocations") or [])
    if info.get("country", {}).get("descriptor"):
        parts.append(info["country"]["descriptor"])
    return " | ".join(dict.fromkeys(p for p in parts if p))


def public_url(board_url: str, external_path: str) -> str:
    base, _, site = parse_url(board_url)
    return f"{base}/{site}{external_path}"


def to_job(raw: dict[str, Any], employer: str, sector: str,
           get_detail: Optional[Callable[[str], dict[str, Any]]] = None,
           board_url: str = "") -> Job:
    full = get_detail(raw["externalPath"]) if get_detail else {}
    info = full.get("jobPostingInfo") or {}
    desc = html_to_text(info.get("jobDescription"))
    loc = location_text(info) or raw.get("locationsText", "")
    _, is_london, uk_remote = location_flags(loc)
    remote_type = (info.get("remoteType") or "").lower()
    pattern = ("hybrid" if "hybrid" in remote_type else "remote" if "remote" in remote_type
               else work_pattern(loc, desc[:1500]))
    url = info.get("externalUrl") or (public_url(board_url, raw["externalPath"]) if board_url
                                       else raw.get("externalPath", ""))
    ttype = info.get("timeType")
    return Job(
        source="workday", source_job_id=info.get("jobReqId") or raw.get("externalPath"),
        url=url, apply_url=url, employer=employer, title=(info.get("title") or raw["title"]).strip(),
        description_text=desc, location_raw=loc, is_london=is_london, is_uk_remote=uk_remote,
        work_pattern=pattern, sector=sector, is_target_brand=True, status="live",
        contract_type=None if ttype in (None, "Full time", "Full-Time") else ttype,
        posted_at=parse_dt(info.get("startDate")),
        raw_json={"list": raw, "info": {k: v for k, v in info.items() if k != "jobDescription"}},
    )


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    """'2 Locations' is ambiguous, so it returns None and the detail call decides."""
    loc = raw.get("locationsText") or ""
    return raw.get("title", ""), None if (not loc or _MULTI.match(loc)) else loc
