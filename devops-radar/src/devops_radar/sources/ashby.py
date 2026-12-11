"""Ashby public job board API: api.ashbyhq.com/posting-api."""
from __future__ import annotations

from typing import Any, Optional

from devops_radar.models import Job
from devops_radar.sources.common import annualise, html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession

_PATTERN = {"hybrid": "hybrid", "remote": "remote", "onsite": "onsite", "on-site": "onsite"}


def fetch(session: PoliteSession, slug: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    data = session.get_json(
        f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
    return [j for j in data.get("jobs", []) if j.get("isListed", True)]


def location_text(raw: dict[str, Any]) -> str:
    parts = [raw.get("location") or ""]
    parts += [s.get("location", "") for s in raw.get("secondaryLocations") or []]
    addr = ((raw.get("address") or {}).get("postalAddress") or {})
    parts += [addr.get("addressLocality", ""), addr.get("addressCountry", "")]
    return " | ".join(dict.fromkeys(p for p in parts if p))


def _salary(raw: dict[str, Any]) -> dict[str, Any]:
    comp = raw.get("compensation") or {}
    for c in comp.get("summaryComponents") or []:
        if c.get("compensationType") == "Salary" and (c.get("minValue") or c.get("maxValue")):
            interval = (c.get("interval") or "").upper()
            period = "annual" if "YEAR" in interval else "monthly" if "MONTH" in interval else \
                "daily" if "DAY" in interval else "hourly" if "HOUR" in interval else None
            return dict(salary_min=annualise(c.get("minValue"), period),
                        salary_max=annualise(c.get("maxValue"), period),
                        salary_currency=c.get("currencyCode") or "GBP", salary_period=period,
                        salary_stated=True, salary_text=comp.get("compensationTierSummary"))
    return {}


def to_job(raw: dict[str, Any], employer: str, sector: str) -> Job:
    loc = location_text(raw)
    desc = raw.get("descriptionPlain") or html_to_text(raw.get("descriptionHtml"))
    _, is_london, uk_remote = location_flags(loc)
    pattern = _PATTERN.get((raw.get("workplaceType") or "").lower()) or work_pattern(loc, desc[:1500])
    return Job(
        source="ashby", source_job_id=raw["id"], url=raw["jobUrl"], apply_url=raw.get("applyUrl"),
        employer=employer, title=raw["title"].strip(), description_text=desc, location_raw=loc,
        is_london=is_london, is_uk_remote=uk_remote or (pattern == "remote" and "UK" in loc),
        work_pattern=pattern, sector=sector, is_target_brand=True, status="live",
        employer_type="unknown", posted_at=parse_dt(raw.get("publishedAt")), **_salary(raw),
        raw_json={k: v for k, v in raw.items() if k not in ("descriptionHtml", "descriptionPlain")},
    )
