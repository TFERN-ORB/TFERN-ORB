"""Hand-written sample jobs for dry-run demos and tests. Never written to the real DB."""
from __future__ import annotations

from datetime import date, timedelta

from radar.models import Job


def sample_jobs(today: date) -> list[Job]:
    common = dict(source="sample", status="live", employer_type="in_house", is_london=True)
    return [
        Job(**common, title="Senior Partnerships Manager", employer="Flo Health",
            url="https://example.com/flo/123", location_raw="London (hybrid, 3 days)",
            work_pattern="hybrid", salary_min=62000, salary_max=72000, salary_stated=True,
            sector="womens_health", is_sales=False, is_sales_confidence=0.92, fit_score=91,
            fit_reason="In-house partnerships role at a women's health app; owns existing partner relationships, no quota.",
            watch_outs="Some travel to Berlin office.", closing_date=today + timedelta(days=12)),
        Job(**common, title="Client Success Manager", employer="Strava",
            url="https://example.com/strava/456", location_raw="London",
            work_pattern="hybrid", salary_min=58000, salary_max=65000, salary_stated=True,
            sector="fitness_sport", is_sales=False, is_sales_confidence=0.85, fit_score=82,
            fit_reason="Manages relationships with brand partners on the Strava platform.",
            watch_outs="Base starts below £60k, so not a perfect match."),
        Job(**common, title="Account Director", employer="Oak National Academy",
            url="https://example.com/oak/789", location_raw="Remote (UK)",
            work_pattern="remote", salary_stated=False, sector="education",
            is_uk_remote=True, is_sales=False, is_sales_confidence=0.8, fit_score=74,
            fit_reason="Account management for school trusts; senior level suggests £55k+.",
            watch_outs="Salary not stated."),
        Job(**common, title="Account Manager", employer="Some Bank plc",
            url="https://example.com/bank/1", location_raw="London", work_pattern="hybrid",
            salary_min=70000, salary_stated=True, sector="other", fit_score=80,
            rejected_reason="excluded industry: banking"),
    ]
