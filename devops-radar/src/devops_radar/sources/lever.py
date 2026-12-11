"""Lever postings API: api.lever.co (and api.eu.lever.co)."""
from __future__ import annotations

from typing import Any, Optional

from devops_radar.models import Job
from devops_radar.sources.common import annualise, html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession

HOSTS = {None: "https://api.lever.co", "eu": "https://api.eu.lever.co"}
_PATTERN = {"hybrid": "hybrid", "remote": "remote", "on-site": "onsite", "onsite": "onsite"}


def fetch(session: PoliteSession, slug: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    data = session.get_json(f"{HOSTS[region]}/v0/postings/{slug}?mode=json")
    if not isinstance(data, list):
        raise ValueError(f"unexpected Lever payload for {slug}")
    return data


def location_text(raw: dict[str, Any]) -> str:
    cat = raw.get("categories") or {}
    parts = [cat.get("location", "")] + list(cat.get("allLocations") or [])
    if raw.get("country"):
        parts.append({"GB": "United Kingdom"}.get(raw["country"], raw["country"]))
    return " | ".join(dict.fromkeys(p for p in parts if p))


def _salary(raw: dict[str, Any]) -> dict[str, Any]:
    sr = raw.get("salaryRange") or {}
    if not (sr.get("min") or sr.get("max")):
        return {}
    period = {"per-year-salary": "annual", "per-month-salary": "monthly",
              "per-day-wage": "daily", "per-hour-wage": "hourly"}.get(sr.get("interval"), None)
    return dict(salary_min=annualise(sr.get("min"), period), salary_max=annualise(sr.get("max"), period),
                salary_currency=sr.get("currency") or "GBP", salary_period=period,
                salary_stated=True, salary_text=raw.get("salaryDescriptionPlain"))


def to_job(raw: dict[str, Any], employer: str, sector: str, region: Optional[str] = None) -> Job:
    loc = location_text(raw)
    desc = "\n\n".join(filter(None, [
        raw.get("openingPlain"), raw.get("descriptionBodyPlain") or raw.get("descriptionPlain"),
        "\n".join(f"{l.get('text')}: {l.get('content', '')}" for l in raw.get("lists") or []),
        raw.get("additionalPlain"),
    ]))
    desc = html_to_text(desc) if "<" in desc else desc
    _, is_london, uk_remote = location_flags(loc)
    commitment = (raw.get("categories") or {}).get("commitment", "")
    pattern = _PATTERN.get((raw.get("workplaceType") or "").lower()) or work_pattern(loc, commitment, desc[:1500])
    if pattern == "remote" and raw.get("country") == "GB":
        uk_remote = True
    return Job(
        source="lever", source_job_id=raw["id"], url=raw["hostedUrl"], apply_url=raw.get("applyUrl"),
        employer=employer, title=raw["text"].strip(), description_text=desc, location_raw=loc,
        is_london=is_london, is_uk_remote=uk_remote, work_pattern=pattern, sector=sector,
        is_target_brand=True, status="live", posted_at=parse_dt(raw.get("createdAt")),
        **_salary(raw),
        raw_json={k: v for k, v in raw.items() if k not in ("description", "descriptionPlain",
                  "descriptionBody", "descriptionBodyPlain", "additional", "additionalPlain",
                  "opening", "openingPlain", "lists")},
    )
