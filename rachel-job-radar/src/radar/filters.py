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


# --- agency filter (spec §1 hard exclusions, applied to job-board sources in phase 4) ---------
import re as _re

from radar.models import normalise_employer


def _word_in(needle: str, hay: str) -> bool:
    return bool(_re.search(r"(?<![a-z0-9])" + _re.escape(needle) + r"(?![a-z0-9])", hay))


_AGENCY_SUFFIX = {"recruitment", "recruiting", "specialist", "talent", "search", "people", "personnel",
                  "resourcing", "consulting", "consultancy", "staffing", "solutions", "partners",
                  "global", "international", "and", "selection", "executive", "digital", "creative"}


def _is_agency_name(agency: str, employer: str) -> bool:
    """'Hays' matches 'Hays', 'Hays Specialist Recruitment'; not 'Hays Travel'."""
    a, e = normalise_employer(agency), normalise_employer(employer)
    if e == a:
        return True
    if not e.startswith(a + " "):
        return False
    return all(w in _AGENCY_SUFFIX for w in e[len(a) + 1:].split())


def agency_reason(job: Job, blocklist: dict[str, list[str]]) -> tuple[str | None, str | None]:
    """Return (employer_type, reason) if the posting is from a recruitment agency or a
    non-sports/fashion creative agency, else (None, None)."""
    for name in blocklist.get("recruitment_agencies", []):
        if _is_agency_name(name, job.employer):
            return "recruitment_agency", f"recruitment agency: {name}"
    text = f"{job.title}\n{job.description_text}".lower()
    for phrase in blocklist.get("recruitment_phrases", []):
        if _word_in(phrase.lower(), text):
            return "recruitment_agency", f"agency phrase: '{phrase}'"
    emp_text = f"{job.employer} {job.description_text[:600]}".lower()
    for marker in blocklist.get("creative_agency_markers", []):
        if marker in emp_text:
            if any(_word_in(x, emp_text) for x in blocklist.get("agency_exception_markers", [])):
                return None, None  # sports- or fashion-focused agencies are allowed
            return "creative_agency", f"agency employer: '{marker}'"
    return None, None


def apply_agency_filter(job: Job, blocklist: dict[str, list[str]]) -> Job:
    etype, reason = agency_reason(job, blocklist)
    if etype:
        job.employer_type = etype
        job.rejected_reason = job.rejected_reason or reason
    return job


# --- title and qualification rules (spec 5.4; slice of phase 7) ------------------------------
def rule_reason(job: Job, criteria: dict[str, Any]) -> str | None:
    """Why the cheap rules reject this job, or None. Whole-word matches, case-insensitive."""
    title = job.title.lower()
    for word in criteria.get("title_exclude", []):
        if _word_in(word.lower(), title):
            return f"title: '{word}'"
    for word in criteria.get("technical_title_markers", []):
        if _word_in(word.lower(), title):
            return f"too technical: '{word}'"
    text = f"{title}\n{job.description_text.lower()}"
    for q in criteria.get("excluded_qualifications", []):
        if _word_in(q.lower(), text):
            return f"asks for a PM qualification: '{q}'"
    return None


def apply_rule_filter(job: Job, criteria: dict[str, Any]) -> Job:
    if not job.rejected_reason:
        job.rejected_reason = rule_reason(job, criteria)
    return job
