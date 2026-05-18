from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    smtp_host: str = field(default_factory=lambda: os.environ.get("SMTP_HOST", "smtp.gmail.com"))
    smtp_port: int = field(default_factory=lambda: int(os.environ.get("SMTP_PORT", "587")))
    smtp_user: str = field(default_factory=lambda: os.environ.get("SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: os.environ.get("SMTP_PASSWORD", ""))
    email_from: str = field(default_factory=lambda: os.environ.get("EMAIL_FROM", ""))
    email_to: str = field(default_factory=lambda: os.environ.get("EMAIL_TO", "tom.f@weareorbis.com"))

    youtube_api_key: str = field(default_factory=lambda: os.environ.get("YOUTUBE_API_KEY", ""))
    github_token: str = field(default_factory=lambda: os.environ.get("GITHUB_TOKEN", ""))
    meetup_api_key: str = field(default_factory=lambda: os.environ.get("MEETUP_API_KEY", ""))
    sched_cookie: str = field(default_factory=lambda: os.environ.get("SCHED_COOKIE", ""))

    request_delay_seconds: float = field(
        default_factory=lambda: float(os.environ.get("REQUEST_DELAY_SECONDS", "2.0"))
    )
    user_agent: str = "k8s-speaker-scout/1.0 (contact: tom.f@weareorbis.com)"

    schedule_day_of_week: str = field(
        default_factory=lambda: os.environ.get("SCHEDULE_DAY_OF_WEEK", "mon")
    )
    schedule_hour: int = field(
        default_factory=lambda: int(os.environ.get("SCHEDULE_HOUR", "8"))
    )

    db_path: str = field(default_factory=lambda: os.environ.get("DB_PATH", "data/speakers.db"))

    sched_hosts: list[str] = field(default_factory=lambda: [
        "kccnceu2025.sched.com",
        "kccncna2024.sched.com",
        "kccnceu2024.sched.com",
    ])
