from __future__ import annotations

import json
import logging
import re

from bs4 import BeautifulSoup

from ..config import Config
from ..models.candidate import SpeakerCandidate
from .base import BaseScraper

logger = logging.getLogger(__name__)

_SPEAKER_PATTERNS = [
    re.compile(r'\*\*(?:Speaker|Presenter|Talk by)[:\s]+\*\*\s*(.+)', re.IGNORECASE),
    re.compile(r'(?:Speaker|Presenter|Talk by)[:\s]+\*?\*?([A-Z][a-z]+ [A-Z][a-z]+)', re.IGNORECASE),
    re.compile(r'^[-•]\s*([A-Z][a-z]+ [A-Z][a-z]+)\s*[(\-–]', re.MULTILINE),
]

_LINK_RE = re.compile(r'https?://\S+')


class MeetupScraper(BaseScraper):
    name = "meetup"

    def __init__(self, config: Config, group_slug: str, event_name_prefix: str) -> None:
        super().__init__(config)
        self.group_slug = group_slug
        self.event_name_prefix = event_name_prefix

    def scrape(self) -> list[SpeakerCandidate]:
        events = self._fetch_events()
        candidates = []
        for event in events:
            try:
                candidates.extend(self._parse_event(event))
            except Exception as exc:
                logger.warning("Error parsing meetup event %s: %s", event.get("id"), exc)
        return candidates

    def _fetch_events(self) -> list[dict]:
        api_url = f"https://api.meetup.com/{self.group_slug}/events"
        params = {"status": "past,upcoming", "page": 50, "fields": "description,short_description"}
        headers = {}
        if self.config.meetup_api_key:
            headers["Authorization"] = f"Bearer {self.config.meetup_api_key}"

        try:
            resp = self._get(api_url, params=params, headers=headers)
            if resp.status_code in (401, 403):
                raise PermissionError("API auth required")
            return resp.json() if isinstance(resp.json(), list) else []
        except Exception as exc:
            logger.info("Meetup API unavailable for %s (%s), falling back to HTML", self.group_slug, exc)
            return self._fetch_events_html()

    def _fetch_events_html(self) -> list[dict]:
        url = f"https://www.meetup.com/{self.group_slug}/events/"
        try:
            resp = self._get(url)
        except Exception as exc:
            logger.warning("Could not fetch meetup HTML for %s: %s", self.group_slug, exc)
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        events = []

        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                if isinstance(data, list):
                    for item in data:
                        if item.get("@type") == "Event":
                            events.append(self._ld_json_to_event(item))
                elif data.get("@type") == "Event":
                    events.append(self._ld_json_to_event(data))
            except (json.JSONDecodeError, AttributeError):
                pass

        return events

    def _ld_json_to_event(self, data: dict) -> dict:
        return {
            "id": data.get("url", ""),
            "name": data.get("name", ""),
            "description": data.get("description", ""),
            "link": data.get("url", ""),
        }

    def _parse_event(self, event: dict) -> list[SpeakerCandidate]:
        event_title = event.get("name", self.event_name_prefix)
        description = event.get("description", "")
        event_url = event.get("link", event.get("id", ""))

        soup = BeautifulSoup(description, "lxml")
        text = soup.get_text(" ", strip=True)
        links_in_desc = _LINK_RE.findall(description)
        bio_context = text + " " + " ".join(links_in_desc)

        speakers = self._extract_speakers(text)
        if not speakers:
            return []

        candidates = []
        for speaker_name in speakers:
            candidates.append(SpeakerCandidate(
                name=speaker_name,
                event_name=f"{self.event_name_prefix} — {event_title}",
                talk_title=event_title,
                source_url=event_url,
                bio_raw=bio_context,
            ))
        return candidates

    def _extract_speakers(self, text: str) -> list[str]:
        found = []
        for pattern in _SPEAKER_PATTERNS:
            for m in pattern.finditer(text):
                name = m.group(1).strip().rstrip(".,")
                if 3 < len(name) < 60 and name not in found:
                    found.append(name)
        return found


class LKUGScraper(MeetupScraper):
    name = "meetup_lkug"

    def __init__(self, config: Config) -> None:
        super().__init__(config, "London-Kubernetes-User-Group", "London Kubernetes User Group")


class CloudNativeLondonScraper(MeetupScraper):
    name = "meetup_cnl"

    def __init__(self, config: Config) -> None:
        super().__init__(config, "Cloud-Native-London", "Cloud Native London")
