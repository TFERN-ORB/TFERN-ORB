"""Adzuna UK job-search API (https://developer.adzuna.com).

Keys go in query parameters (app_id, app_key), so they are always passed via `params`
and never appear in URLs that might be logged. Descriptions are ~500-character snippets.
"""
from __future__ import annotations

import os
from typing import Any, Iterator

from devops_radar.models import Job
from devops_radar.sources.common import location_flags, parse_dt, work_pattern
from devops_radar.sources.http import PoliteSession

API = "https://api.adzuna.com/v1/api/jobs/gb/search/{page}"


def search(session: PoliteSession, what: str, where: str | None, salary_min: int | None,
           max_days_old: int, pages: int, per_page: int = 50,
           what_exclude: str = "") -> Iterator[dict[str, Any]]:
    for page in range(1, pages + 1):
        params: dict[str, Any] = {
            "app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"],
            "what": what, "results_per_page": per_page, "max_days_old": max_days_old,
            "sort_by": "date", "content-type": "application/json",
        }
        if where:
            params["where"] = where
        if salary_min:
            params["salary_min"] = salary_min
        if what_exclude:
            params["what_exclude"] = what_exclude
        d = session.get_json(API.format(page=page), params=params)
        results = d.get("results") or []
        yield from results
        if len(results) < per_page:
            return


def location_text(raw: dict[str, Any]) -> str:
    loc = raw.get("location") or {}
    area = loc.get("area") or []
    return " | ".join(dict.fromkeys(filter(None, [loc.get("display_name", ""), ", ".join(reversed(area))])))


def to_job(raw: dict[str, Any]) -> Job:
    loc = location_text(raw)
    desc = (raw.get("description") or "").strip()
    _, is_london, uk_remote = location_flags(loc)
    pattern = work_pattern(raw.get("title", ""), desc)
    if pattern == "remote":
        uk_remote = True  # it's a UK board
    predicted = str(raw.get("salary_is_predicted", "0")) == "1"
    has_pay = bool(raw.get("salary_min") or raw.get("salary_max")) and not predicted
    ctype = raw.get("contract_type")
    return Job(
        source="adzuna", source_job_id=str(raw["id"]), url=raw["redirect_url"],
        employer=((raw.get("company") or {}).get("display_name") or "Unknown").strip(),
        title=(raw.get("title") or "").strip(), description_text=desc, location_raw=loc,
        is_london=is_london, is_uk_remote=uk_remote, work_pattern=pattern,
        salary_min=int(raw["salary_min"]) if has_pay and raw.get("salary_min") else None,
        salary_max=int(raw["salary_max"]) if has_pay and raw.get("salary_max") else None,
        salary_period="annual" if has_pay else None, salary_stated=has_pay,
        contract_type=None if ctype in (None, "permanent") else ctype,
        status="live", posted_at=parse_dt(raw.get("created")), raw_json=raw,
    )
