"""Reed jobseeker API (https://www.reed.co.uk/developers/jobseeker).

Basic auth: the API key is the username, the password is empty. `postedByDirectEmployer`
asks Reed to leave out agency postings; the agency filter still runs as a backstop.
Search results carry a snippet; details (full text, salary type, closing date, the
employer's own apply link) are fetched only for jobs that pass the cheap checks.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from devops_radar.models import Job
from devops_radar.sources.common import annualise, html_to_text, location_flags, work_pattern
from devops_radar.sources.http import PoliteSession

API = "https://www.reed.co.uk/api/1.0"
_PERIOD = {"per annum": "annual", "per month": "monthly", "per day": "daily", "per hour": "hourly",
           "per week": None}


def _auth() -> tuple[str, str]:
    return (os.environ["REED_API_KEY"], "")


def reed_date(value: Optional[str]) -> Optional[datetime]:
    """Reed dates are dd/mm/yyyy."""
    try:
        return datetime.strptime(value or "", "%d/%m/%Y").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def search(session: PoliteSession, keywords: str, location: str | None, distance: int,
           minimum_salary: int | None, pages: int, per_page: int = 100) -> Iterator[dict[str, Any]]:
    for page in range(pages):
        params: dict[str, Any] = {"keywords": keywords, "postedByDirectEmployer": "true",
                                  "resultsToTake": per_page, "resultsToSkip": page * per_page}
        if location:
            params.update(locationName=location, distanceFromLocation=distance)
        if minimum_salary:
            params["minimumSalary"] = minimum_salary
        d = session.get_json(f"{API}/search", params=params, auth=_auth())
        results = d.get("results") or []
        yield from results
        if len(results) < per_page:
            return


def detail(session: PoliteSession, job_id: Any) -> dict[str, Any]:
    return session.get_json(f"{API}/jobs/{job_id}", auth=_auth())


def to_job(raw: dict[str, Any], full: dict[str, Any] | None = None) -> Job:
    full = full or {}
    loc = full.get("locationName") or raw.get("locationName") or ""
    desc = html_to_text(full.get("jobDescription") or raw.get("jobDescription"))
    _, is_london, uk_remote = location_flags(loc)
    pattern = work_pattern(raw.get("jobTitle", ""), loc, desc[:2000])
    if pattern == "remote":
        uk_remote = True
    period = _PERIOD.get((full.get("salaryType") or "").lower(), "annual")
    lo = full.get("yearlyMinimumSalary") or annualise(raw.get("minimumSalary"), period)
    hi = full.get("yearlyMaximumSalary") or annualise(raw.get("maximumSalary"), period)
    has_pay = bool(lo or hi)
    expires = reed_date(full.get("expirationDate") or raw.get("expirationDate"))
    url = full.get("jobUrl") or raw.get("jobUrl") or f"https://www.reed.co.uk/jobs/{raw['jobId']}"
    ctype = (full.get("contractType") or "").lower()
    return Job(
        source="reed", source_job_id=str(raw["jobId"]), url=url,
        apply_url=full.get("externalUrl") or url,
        employer=(raw.get("employerName") or "Unknown").strip(), title=raw["jobTitle"].strip(),
        description_text=desc, location_raw=loc, is_london=is_london, is_uk_remote=uk_remote,
        work_pattern=pattern, salary_min=int(lo) if lo else None, salary_max=int(hi) if hi else None,
        salary_currency=raw.get("currency") or "GBP", salary_period=period if has_pay else None,
        salary_stated=has_pay, contract_type=None if ctype in ("", "permanent") else ctype,
        status="live", posted_at=reed_date(raw.get("date")),
        closing_date=expires.date() if expires else None,
        raw_json={"search": raw, "detail": {k: v for k, v in full.items() if k != "jobDescription"}},
    )
