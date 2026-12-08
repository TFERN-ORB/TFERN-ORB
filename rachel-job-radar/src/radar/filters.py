"""Rule logic. Phase 1: the perfect-match rule (spec §1). Phase 7 adds the cheap pre-filter."""
from __future__ import annotations

from typing import Any

from radar.models import Job


def perfect_match_failures(job: Job, criteria: dict[str, Any]) -> list[str]:
    """Return the perfect-match conditions this job fails (empty list = perfect match)."""
    fails: list[str] = []
    if job.rejected_reason:
        fails.append(f"fails hard rules ({job.rejected_reason})")
    if job.is_sales is not False:
        fails.append("is_sales not false")
    floor = criteria["perfect_salary_floor"]
    if not job.salary_stated:
        fails.append("salary not stated")
    elif (job.salary_min or job.salary_max or 0) < floor:
        # Base must reach the floor; use the bottom of the stated range.
        fails.append(f"base below £{floor:,}")
    if job.work_pattern != criteria["perfect_pattern"]:
        fails.append("not hybrid")
    if job.sector not in criteria["perfect_sectors"]:
        fails.append(f"sector {job.sector}")
    if job.employer_type != "in_house":
        fails.append(f"employer {job.employer_type}")
    if (job.fit_score or 0) < criteria["perfect_fit_score"]:
        fails.append(f"fit {job.fit_score}")
    if (job.is_sales_confidence or 0) < criteria["perfect_sales_confidence"]:
        fails.append("low is_sales confidence")
    return fails


def is_perfect_match(job: Job, criteria: dict[str, Any]) -> bool:
    return not perfect_match_failures(job, criteria)
