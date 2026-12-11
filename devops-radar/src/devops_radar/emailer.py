"""Render and send the alert and digest emails (SPEC.md §5.7, §5.8).

Dry run writes out/*.html. Live sending (Gmail API or Resend) needs the go-live switch.
Addresses come from the environment only (RECIPIENT_EMAIL, ADMIN_EMAIL...), never the code:
this repo is public.
"""
from __future__ import annotations

import html as _h
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from jinja2 import Environment, PackageLoader, select_autoescape

from devops_radar.models import Job

_env = Environment(
    loader=PackageLoader("devops_radar", "templates"),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
_PATTERNS = {"hybrid": "Hybrid", "remote": "Remote (UK)", "onsite": "On-site", "unknown": "Pattern not stated"}
_env.filters["pattern_label"] = lambda p: _PATTERNS.get(p, p)
_env.filters["nice_date"] = lambda d: f"{d:%a} {d.day} {d:%b %Y}" if d else ""

# Employer category -> label on the card (target_brands.yaml `sector`).
_SECTORS = {
    "microsoft_partner": "Microsoft partner", "consultancy": "Consultancy",
    "public_sector": "Public sector", "fintech": "Fintech", "payments": "Payments",
    "financial_services": "Financial services", "retail": "Retail", "media": "Media",
    "health": "Health", "energy": "Energy",
}
_env.filters["sector_label"] = lambda s: _SECTORS.get(s or "", "")


def site_name(url: str | None) -> str:
    """'https://jobs.lever.co/acme/…' -> 'jobs.lever.co', shown so the reader knows where a
    link goes."""
    host = urlparse(url or "").hostname or ""
    return host[4:] if host.startswith("www.") else host


def separate_apply(job: Job) -> bool:
    """True when the apply link is a different page from the role's own page."""
    return bool(job.apply_url) and job.apply_url.rstrip("/") != (job.url or "").rstrip("/")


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
    """(to, cc, bcc), from .env or GitHub secrets only. Live senders refuse an empty To."""
    return _addresses("RECIPIENT_EMAIL"), _addresses("CC_EMAIL"), _addresses("BCC_EMAIL")


def _require_to(email: "Email") -> None:
    if not email.to:
        raise SendError("No recipient: set RECIPIENT_EMAIL (in .env or secrets).")


def render_alert(jobs: list[Job]) -> Email:
    to, cc, bcc = recipients()
    if len(jobs) == 1:
        subject = f"Strong match: {jobs[0].title} at {jobs[0].employer}"
    else:
        subject = f"{len(jobs)} strong matches: {jobs[0].title} at {jobs[0].employer} + more"
    html = _env.get_template("alert.html.j2").render(jobs=jobs)
    return Email(subject=subject, html=html, to=to, cc=cc, bcc=bcc, slug=f"alert-{jobs[0].id}")


@dataclass
class Digest:
    today: date
    strong: list[Job]
    matches: list[Job]
    closing: list[Job]
    quiet_brands: list[str]
    total: int

    @property
    def shown(self) -> int:
        return len(self.strong) + len(self.matches)

    @property
    def job_ids(self) -> list[str]:
        return [j.id for j in self.strong + self.matches]


def render_digest(d: Digest) -> Email:
    to, cc, bcc = recipients()
    n = d.shown
    subject = (f"Azure DevOps radar: {n} role{'s' if n != 1 else ''} · "
               f"{d.today:%a} {d.today.day} {d.today:%b}")
    html = _env.get_template("digest.html.j2").render(
        today=d.today, strong=d.strong, matches=d.matches, closing=d.closing,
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
            f"Subject: {email.subject}\nTo: {', '.join(email.to) or '(RECIPIENT_EMAIL not set)'}\n"
            f"Cc: {', '.join(email.cc) or '-'}\nBcc: {', '.join(email.bcc) or '-'}\n-->\n"
        )
        path.write_text(header + email.html, encoding="utf-8")
        return str(path)


GMAIL_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
RESEND_URL = "https://api.resend.com/emails"
GO_LIVE_VAR = "DEVOPS_RADAR_GO_LIVE"   # its own switch: Rachel's RADAR_GO_LIVE never applies


class SendError(RuntimeError):
    """A provider refused the email. The message never contains a token."""


def plain_text(html: str) -> str:
    """Rough plain-text alternative for clients that don't show HTML."""
    text = re.sub(r"(?is)<(style|script)[^>]*>.*?</\1>", "", html)
    text = re.sub(r"(?is)<a [^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", r"\2 (\1)", text)
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|h[1-6]|li)>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = _h.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def to_mime(email: Email, sender: str | None = None) -> bytes:
    """RFC 5322 message (multipart/alternative). Bcc is kept in the envelope only by Gmail."""
    from email.message import EmailMessage

    m = EmailMessage()
    if sender:
        m["From"] = sender
    m["To"] = ", ".join(email.to)
    if email.cc:
        m["Cc"] = ", ".join(email.cc)
    if email.bcc:
        m["Bcc"] = ", ".join(email.bcc)  # Gmail strips this header before delivery
    m["Subject"] = email.subject
    m.set_content(plain_text(email.html))
    m.add_alternative(email.html, subtype="html")
    return m.as_bytes()


class GmailSender:
    """Sends from a Gmail account via the Gmail API, using an OAuth refresh token
    (scope gmail.send). Secrets come from the environment only."""

    def __init__(self, client_id: str, client_secret: str, refresh_token: str, session=None):
        import requests

        self._creds = (client_id, client_secret, refresh_token)
        self._http = session or requests.Session()
        self._token: str | None = None

    def _access_token(self) -> str:
        if self._token:
            return self._token
        cid, secret, refresh = self._creds
        r = self._http.post(GMAIL_TOKEN_URL, data={
            "client_id": cid, "client_secret": secret,
            "refresh_token": refresh, "grant_type": "refresh_token",
        }, timeout=30)
        if r.status_code != 200:
            raise SendError(f"Gmail token refresh failed: HTTP {r.status_code}")
        self._token = r.json()["access_token"]
        return self._token

    def send(self, email: Email) -> str:
        import base64

        _require_to(email)
        raw = base64.urlsafe_b64encode(to_mime(email)).decode("ascii")
        r = self._http.post(GMAIL_SEND_URL, json={"raw": raw}, timeout=30,
                            headers={"Authorization": f"Bearer {self._access_token()}"})
        if r.status_code != 200:
            raise SendError(f"Gmail send failed: HTTP {r.status_code}")
        return f"gmail:{r.json().get('id', '?')}"


class ResendSender:
    """Sends through Resend from a verified domain (EMAIL_FROM)."""

    def __init__(self, api_key: str, sender: str, session=None):
        import requests

        self._key = api_key
        self._from = sender
        self._http = session or requests.Session()

    def send(self, email: Email) -> str:
        _require_to(email)
        body = {"from": self._from, "to": email.to, "subject": email.subject,
                "html": email.html, "text": plain_text(email.html)}
        if email.cc:
            body["cc"] = email.cc
        if email.bcc:
            body["bcc"] = email.bcc
        r = self._http.post(RESEND_URL, json=body, timeout=30,
                            headers={"Authorization": f"Bearer {self._key}"})
        if r.status_code not in (200, 201):
            raise SendError(f"Resend send failed: HTTP {r.status_code}")
        return f"resend:{r.json().get('id', '?')}"


def live_sender(session=None) -> Sender:
    """Gmail if its three secrets are set, else Resend; SystemExit if neither."""
    env = os.environ
    gmail = [env.get(k, "").strip() for k in ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN")]
    if all(gmail):
        return GmailSender(*gmail, session=session)
    if env.get("RESEND_API_KEY", "").strip():
        sender = env.get("EMAIL_FROM", "").strip()
        if not sender:
            raise SystemExit("RESEND_API_KEY is set but EMAIL_FROM (a verified Resend sender) is not.")
        return ResendSender(env["RESEND_API_KEY"].strip(), sender, session=session)
    raise SystemExit(
        "No email credentials: set GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET and GMAIL_REFRESH_TOKEN "
        "(or RESEND_API_KEY + EMAIL_FROM)."
    )


def get_sender(dry_run: bool, out_dir: Path, session=None) -> Sender:
    """Dry run unless the go-live switch is on. Real emails only go out once Tom has seen a
    test (`devops-radar test-email`) and said "go live" (DEVOPS_RADAR_GO_LIVE=1 in secrets)."""
    if dry_run:
        return DryRunSender(out_dir)
    if os.environ.get(GO_LIVE_VAR, "").strip() != "1":
        raise SystemExit(
            f"Live sending is off: Tom hasn't said 'go live' yet ({GO_LIVE_VAR} is not 1). "
            "Use --dry-run, or `devops-radar test-email` to send a test to ADMIN_EMAIL."
        )
    return live_sender(session)


def test_email(sample: Email) -> Email:
    """The same email, addressed to ADMIN_EMAIL only (no CC/BCC)."""
    admin = _addresses("ADMIN_EMAIL")
    if not admin:
        raise SystemExit("Set ADMIN_EMAIL (in .env or secrets) for the test email.")
    return Email(subject=f"[TEST] {sample.subject}", html=sample.html, to=admin, slug=f"test-{sample.slug}")
