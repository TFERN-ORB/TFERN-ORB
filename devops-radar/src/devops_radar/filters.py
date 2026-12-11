"""Rule logic (SPEC.md §1): the strong-match rule, the agency filter and title rules.
The description reading (AKS, Terraform, AWS/GCP, location, pay) is in `matching.py`."""
from __future__ import annotations

from typing import Any

from devops_radar.models import Job


def meets_pay_floor(job: Job, criteria: dict[str, Any]) -> bool:
    """Stated pay reaches the floor: £salary_floor a year, or £day_rate_floor a day for day
    rates. A range counts if its top reaches it."""
    top = job.salary_max or job.salary_min or 0
    if job.salary_period == "daily":
        return top / 220 >= criteria["day_rate_floor"]
    return top >= criteria["salary_floor"]


def strong_match_failures(job: Job, criteria: dict[str, Any]) -> list[str]:
    """Return the strong-match conditions this job fails (empty list = strong match)."""
    fails: list[str] = []
    if job.rejected_reason:
        fails.append(f"fails hard rules ({job.rejected_reason})")
    if not job.aks_evidence:
        fails.append("no AKS evidence")
    elif job.aks_inferred:
        fails.append("AKS inferred, not named")
    if not job.terraform_evidence:
        fails.append("no Terraform evidence")
    if job.other_cloud_mentions:
        fails.append("mentions AWS/GCP")
    if not job.salary_stated:
        if criteria.get("strong_requires_pay_stated", True):
            fails.append("salary not stated")
    elif not meets_pay_floor(job, criteria):
        fails.append("pay below the floor")
    if job.employer_type == "recruitment_agency":
        fails.append("agency")
    return fails


def is_strong_match(job: Job, criteria: dict[str, Any]) -> bool:
    return not strong_match_failures(job, criteria)


# --- agency filter (spec §1 hard exclusions, applied to job-board sources in phase 4) ---------
import re as _re

from devops_radar.models import normalise_employer


def _word_in(needle: str, hay: str) -> bool:
    return bool(_re.search(r"(?<![a-z0-9])" + _re.escape(needle) + r"(?![a-z0-9])", hay))


_AGENCY_SUFFIX = {"recruitment", "recruiting", "specialist", "talent", "search", "people", "personnel",
                  "resourcing", "consulting", "consultancy", "staffing", "solutions", "partners",
                  "global", "international", "and", "selection", "executive", "digital", "creative",
                  "group", "technology", "it", "uk", "ltd", "limited"}


def _is_agency_name(agency: str, employer: str) -> bool:
    """'Hays' matches 'Hays', 'Hays Specialist Recruitment'; not 'Hays Travel'."""
    a, e = normalise_employer(agency), normalise_employer(employer)
    if e == a:
        return True
    if not e.startswith(a + " "):
        return False
    return all(w in _AGENCY_SUFFIX for w in e[len(a) + 1:].split())


def agency_reason(job: Job, blocklist: dict[str, list[str]]) -> tuple[str | None, str | None]:
    """Return (employer_type, reason) if the posting is from a recruitment agency, else
    (None, None)."""
    for name in blocklist.get("recruitment_agencies", []):
        if _is_agency_name(name, job.employer):
            return "recruitment_agency", f"recruitment agency: {name}"
    text = f"{job.title}\n{job.description_text}".lower()
    for phrase in blocklist.get("recruitment_phrases", []):
        if _word_in(phrase.lower(), text):
            return "recruitment_agency", f"agency phrase: '{phrase}'"
    return None, None


def apply_agency_filter(job: Job, blocklist: dict[str, list[str]]) -> Job:
    etype, reason = agency_reason(job, blocklist)
    if etype:
        job.employer_type = etype
        job.rejected_reason = job.rejected_reason or reason
    return job


# --- title rules -----------------------------------------------------------------------------
def rule_reason(job: Job, criteria: dict[str, Any]) -> str | None:
    """Why the cheap title rules reject this job, or None. Whole words, case-insensitive."""
    title = job.title.lower()
    for word in criteria.get("title_exclude", []):
        if _word_in(word.lower(), title):
            return f"title: '{word}'"
    return None


def apply_rule_filter(job: Job, criteria: dict[str, Any]) -> Job:
    if not job.rejected_reason:
        job.rejected_reason = rule_reason(job, criteria)
    return job


# --- excluded employers (Tom, 2026-12-11: giants and big/Indian consultancies) ----------------
def excluded_reason(job: Job, excluded: dict[str, list[str]]) -> str | None:
    """'HSBC' catches 'HSBC UK Bank plc' (whole-word prefix of the normalised name)."""
    e = normalise_employer(job.employer)
    labels = {"giant_employers": "large employer", "consultancies": "large consultancy"}
    for key, label in labels.items():
        for name in excluded.get(key, []) or []:
            n = normalise_employer(name)
            if n and (e == n or e.startswith(n + " ")):
                return f"excluded employer ({label}): {name}"
    return None


# --- priorities (Tom, 2026-12-11) ------------------------------------------------------------
def priority_reasons(job: Job, criteria: dict[str, Any], brand: dict[str, Any]) -> list[str]:
    """Which of Tom's priorities this role meets: £100k+, fintech/payments, 10-1000 staff."""
    p = criteria.get("priority") or {}
    out: list[str] = []
    if job.salary_stated:
        top = job.salary_max or job.salary_min or 0
        if (top / 220 >= p.get("day_rate", 700)) if job.salary_period == "daily" else top >= p.get("salary", 100000):
            out.append("£100k+")
    sector = brand.get("sector") or job.sector
    if sector in set(p.get("sectors", [])):
        out.append("fintech/payments")
    else:
        text = f"{job.title}\n{job.description_text}".lower()
        if any(_word_in(ph.lower(), text) for ph in p.get("sector_phrases", [])):
            out.append("fintech/payments (from the advert)")
    size = brand.get("employees")
    if isinstance(size, int) and p.get("size_min", 10) <= size <= p.get("size_max", 1000):
        out.append(f"{p.get('size_min', 10)}-{p.get('size_max', 1000)} staff")
    return out
