"""Recruitee career sites: {careers site}/api/offers/ returns every published offer.
Brand config: `ats: recruitee`, `url: https://jobs.example.com` (or https://SLUG.recruitee.com)."""
from __future__ import annotations

from typing import Any, Optional

from devops_radar.models import Job
from devops_radar.sources.common import annualise, html_to_text, location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession

_PERIOD = {"year": "annual", "month": "monthly", "day": "daily", "hour": "hourly"}


def fetch(session: PoliteSession, url: str, region: Optional[str] = None) -> list[dict[str, Any]]:
    return session.get_json(url.rstrip("/") + "/api/offers/").get("offers", [])


def list_fields(raw: dict[str, Any]) -> tuple[str, Optional[str]]:
    return raw["title"], _loc(raw) or None


def _loc(raw: dict[str, Any]) -> str:
    parts = [l.get("name", "") + (f", {l['country']}" if l.get("country") else "") for l in raw.get("locations") or []]
    return " | ".join(dict.fromkeys(p for p in parts + [raw.get("location") or ""] if p))


def to_job(raw: dict[str, Any], employer: str, sector: str) -> Job:
    loc = _loc(raw)
    desc = html_to_text((raw.get("description") or "") + (raw.get("requirements") or ""))
    _, is_london, uk_remote = location_flags(loc)
    pattern = "hybrid" if raw.get("hybrid") else "remote" if raw.get("remote") else \
        "onsite" if raw.get("on_site") else work_pattern(loc, desc[:1500])
    sal = raw.get("salary") or {}
    period = _PERIOD.get(sal.get("period"))
    has_pay = bool(sal.get("min") or sal.get("max"))
    ctype = raw.get("employment_type_code") or ""
    return Job(
        source="recruitee", source_job_id=str(raw["id"]), url=raw["careers_url"],
        apply_url=raw.get("careers_apply_url"), employer=employer, title=raw["title"].strip(),
        description_text=desc, location_raw=loc, is_london=is_london,
        is_uk_remote=uk_remote or (pattern == "remote" and raw.get("country_code") == "GB"),
        work_pattern=pattern, sector=sector, is_target_brand=True, status="live",
        contract_type="Fixed term" if "fixed_term" in ctype else None,
        salary_min=annualise(sal.get("min"), period) if has_pay else None,
        salary_max=annualise(sal.get("max"), period) if has_pay else None,
        salary_currency=sal.get("currency") or "GBP", salary_period=period if has_pay else None,
        salary_stated=has_pay, posted_at=parse_dt((raw.get("published_at") or "").replace(" UTC", "+00:00")),
        closing_date=(parse_dt(raw["close_at"]).date() if raw.get("close_at") and parse_dt(raw["close_at"]) else None),
        raw_json={k: v for k, v in raw.items() if k not in ("description", "requirements", "translations")},
    )
