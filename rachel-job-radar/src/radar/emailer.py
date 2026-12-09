"""Render and send the alert and digest emails.

Phase 1: only the dry-run sender exists (writes out/*.html). Phase 10 adds Gmail / Resend.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from jinja2 import Environment, PackageLoader, select_autoescape

from radar.models import Job

_env = Environment(
    loader=PackageLoader("radar", "templates"),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
_PATTERNS = {"hybrid": "Hybrid", "remote": "Remote", "onsite": "Office-based", "unknown": "Pattern n/k"}
_env.filters["pattern_label"] = lambda p: _PATTERNS.get(p, p)
_env.filters["nice_date"] = lambda d: f"{d:%a} {d.day} {d:%b %Y}" if d else ""


def site_name(url: str | None) -> str:
    """'https://jobs.lever.co/peppy/…' -> 'jobs.lever.co', shown so the reader knows where a
    link goes."""
    host = urlparse(url or "").hostname or ""
    return host[4:] if host.startswith("www.") else host


def separate_apply(job: Job) -> bool:
    """True when the apply link is a different page from the role's own page."""
    return bool(job.apply_url) and job.apply_url.rstrip("/") != (job.url or "").rstrip("/")


# Sector -> (emoji tag, accent colour) for the job cards.
_SECTORS = {
    "fashion": ("👗 Fashion", "#c2185b"),
    "fitness_sport": ("🏃 Fitness & sport", "#0a8f5a"),
    "education": ("🎓 Education", "#2f5d8a"),
    "womens_health": ("🌸 Women's health", "#b0417a"),
    "media": ("📺 Media & entertainment", "#6a3df0"),
    "retail": ("🛍️ Retail", "#d97706"),
    "other": ("✨ Worth a look", "#ff5a36"),
    "unknown": ("✨ Worth a look", "#ff5a36"),
}
_PATTERN_EMOJI = {"hybrid": "🏠🏢", "remote": "💻", "onsite": "🏢", "unknown": "❔"}
_env.filters["sector_tag"] = lambda s: _SECTORS.get(s, _SECTORS["other"])[0]
_env.filters["sector_colour"] = lambda s: _SECTORS.get(s, _SECTORS["other"])[1]
_env.filters["pattern_emoji"] = lambda p: _PATTERN_EMOJI.get(p, "❔")
_env.filters["site_name"] = site_name
_env.tests["separate_apply"] = separate_apply


@dataclass
class Email:
    subject: str
    html: str
    to: list[str]
    bcc: list[str] = field(default_factory=list)
    cc: list[str] = field(default_factory=list)
    slug: str = "email"


def _addresses(var: str) -> list[str]:
    """Comma-separated addresses from an environment variable (kept out of the repo)."""
    return [a.strip() for a in os.environ.get(var, "").split(",") if a.strip()]


def recipients() -> tuple[list[str], list[str], list[str]]:
    """(to, cc, bcc). CC_EMAIL / BCC_EMAIL live in .env or GitHub secrets, never in code."""
    to = os.environ.get("RECIPIENT_EMAIL", "rachelbostock19@gmail.com")
    return [to], _addresses("CC_EMAIL"), _addresses("BCC_EMAIL")


def render_alert(jobs: list[Job]) -> Email:
    to, cc, bcc = recipients()
    if len(jobs) == 1:
        subject = f"🔥 Perfect match: {jobs[0].title} at {jobs[0].employer}"
    else:
        subject = f"🔥 {len(jobs)} perfect matches: {jobs[0].title} at {jobs[0].employer} + more"
    html = _env.get_template("alert.html.j2").render(jobs=jobs)
    return Email(subject=subject, html=html, to=to, cc=cc, bcc=bcc, slug=f"alert-{jobs[0].id}")


@dataclass
class Digest:
    today: date
    perfect: list[Job]
    strong: list[Job]
    closing: list[Job]
    quiet_brands: list[str]
    total: int

    @property
    def shown(self) -> int:
        return len(self.perfect) + len(self.strong)

    @property
    def job_ids(self) -> list[str]:
        return [j.id for j in self.perfect + self.strong]


def render_digest(d: Digest) -> Email:
    to, cc, bcc = recipients()
    subject = f"🔥 Hot to trot: your roles for Fri {d.today.day} {d.today:%b}"
    html = _env.get_template("digest.html.j2").render(
        today=d.today, perfect=d.perfect, strong=d.strong, closing=d.closing,
        quiet_brands=d.quiet_brands, total=d.total, shown=d.shown, more=d.total - d.shown,
    )
    return Email(subject=subject, html=html, to=to, cc=cc, bcc=bcc, slug=f"digest-{d.today.isoformat()}")


class Sender(Protocol):
    def send(self, email: Email) -> str: ...


class DryRunSender:
    """Writes each email to out/<slug>.html with the headers in an HTML comment."""

    def __init__(self, out_dir: Path):
        self.out_dir = Path(out_dir)

    def send(self, email: Email) -> str:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        path = self.out_dir / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', email.slug)}.html"
        header = (
            f"<!-- DRY RUN {datetime.now():%Y-%m-%d %H:%M}\n"
            f"Subject: {email.subject}\nTo: {', '.join(email.to)}\n"
            f"Cc: {', '.join(email.cc) or '-'}\nBcc: {', '.join(email.bcc) or '-'}\n-->\n"
        )
        path.write_text(header + email.html, encoding="utf-8")
        return str(path)


def get_sender(dry_run: bool, out_dir: Path) -> Sender:
    if dry_run:
        return DryRunSender(out_dir)
    raise SystemExit(
        "Live email sending is not built yet (phase 10) and stays off until Tom says 'go live'. "
        "Use --dry-run."
    )
