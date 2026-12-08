"""Job model (spec §4)."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

EmployerType = Literal["in_house", "recruitment_agency", "creative_agency", "unknown"]
WorkPattern = Literal["onsite", "hybrid", "remote", "unknown"]
Sector = Literal[
    "fashion", "fitness_sport", "education", "womens_health", "media", "retail", "other", "unknown"
]
Status = Literal["live", "closed", "unknown"]

_SUFFIXES = re.compile(r"\b(ltd|limited|plc|inc|llc|gmbh|uk|group|holdings|co)\b\.?", re.I)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalise_employer(name: str) -> str:
    return re.sub(r"\s+", " ", _SUFFIXES.sub(" ", _norm(name))).strip()


def normalise_title(title: str) -> str:
    # Drop bracketed contract notes like "(12-month FTC)" before hashing.
    return _norm(re.sub(r"[\(\[].*?[\)\]]", " ", title or ""))


def make_job_id(employer: str, title: str, location: str) -> str:
    key = "|".join([normalise_employer(employer), normalise_title(title), _norm(location)])
    return hashlib.sha1(key.encode()).hexdigest()[:16]


class Job(BaseModel):
    """One role. Fields mirror the `jobs` table."""

    id: str = ""
    source: str
    source_job_id: Optional[str] = None
    url: str
    apply_url: Optional[str] = None

    employer: str
    employer_type: EmployerType = "unknown"
    title: str
    contract_type: Optional[str] = None
    description_text: str = ""

    location_raw: str = ""
    is_london: Optional[bool] = None
    is_uk_remote: Optional[bool] = None
    work_pattern: WorkPattern = "unknown"

    salary_text: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    salary_currency: str = "GBP"
    salary_period: Optional[Literal["annual", "monthly", "daily", "hourly"]] = None
    salary_stated: bool = False
    salary_is_ote: bool = False

    sector: Sector = "unknown"
    is_target_brand: bool = False

    # Rule filter result: None = passes; otherwise a short reason it was dropped.
    rejected_reason: Optional[str] = None

    # LLM output
    is_client_services_or_am: Optional[bool] = None
    is_sales: Optional[bool] = None
    is_sales_confidence: Optional[float] = None
    sales_evidence: Optional[str] = None
    fit_score: Optional[int] = Field(default=None, ge=0, le=100)
    fit_reason: Optional[str] = None
    watch_outs: Optional[str] = None
    classified_at: Optional[datetime] = None
    classifier_model: Optional[str] = None

    is_perfect_match: bool = False
    status: Status = "unknown"

    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    last_checked_at: Optional[datetime] = None
    posted_at: Optional[datetime] = None
    closing_date: Optional[date] = None

    alert_sent_at: Optional[datetime] = None
    digest_sent_at: Optional[datetime] = None

    raw_json: Optional[dict[str, Any]] = None

    def model_post_init(self, __context: Any) -> None:
        if not self.id:
            self.id = make_job_id(self.employer, self.title, self.location_raw)

    @property
    def salary_unknown(self) -> bool:
        return not self.salary_stated

    @property
    def salary_display(self) -> str:
        if not self.salary_stated or not (self.salary_min or self.salary_max):
            return "Salary not stated"
        lo, hi = self.salary_min, self.salary_max
        fmt = lambda v: f"£{v / 1000:.0f}k" if v % 1000 == 0 else f"£{v:,}"  # noqa: E731
        if lo and hi and lo != hi:
            s = f"{fmt(lo)}–{fmt(hi)}"
        else:
            s = fmt(lo or hi)
        return s + (" base (OTE quoted)" if self.salary_is_ote else "")
