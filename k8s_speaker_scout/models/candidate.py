from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SpeakerCandidate:
    name: str
    event_name: str
    talk_title: str
    source_url: str
    date_found: datetime = field(default_factory=datetime.utcnow)
    bio_raw: str = ""
    linkedin_url: str | None = None
    github_url: str | None = None
    github_confidence: float = 0.0
    email: str | None = None
    twitter_handle: str | None = None
    location_hint: str = ""

    @property
    def dedup_key(self) -> str:
        raw = "|".join([
            self.name.lower().strip(),
            self.talk_title.lower().strip(),
            self.event_name.lower().strip(),
        ])
        return hashlib.sha256(raw.encode()).hexdigest()
