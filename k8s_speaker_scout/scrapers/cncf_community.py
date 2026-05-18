from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from ..models.candidate import SpeakerCandidate
from .base import BaseScraper

logger = logging.getLogger(__name__)

_DISCOURSE_BASE = "https://community.cncf.io"
_GROUPS = [
    ("london-kubernetes-user-group", "London Kubernetes User Group (CNCF Community)"),
    ("cloud-native-london", "Cloud Native London (CNCF Community)"),
]

_SPEAKER_RE = re.compile(
    r'(?:speaker|presenter|talk by)[:\s]+\*?\*?([A-Z][a-z]+ [A-Z][a-z]+)', re.IGNORECASE
)


class CNCFCommunityScraper(BaseScraper):
    name = "cncf_community"

    def scrape(self) -> list[SpeakerCandidate]:
        candidates = []
        for group_slug, event_prefix in _GROUPS:
            try:
                candidates.extend(self._scrape_group(group_slug, event_prefix))
            except Exception as exc:
                logger.warning("CNCF community scrape failed for %s: %s", group_slug, exc)
        return candidates

    def _scrape_group(self, group_slug: str, event_prefix: str) -> list[SpeakerCandidate]:
        url = f"{_DISCOURSE_BASE}/g/{group_slug}/events.json"
        try:
            resp = self._get(url)
            data = resp.json()
        except Exception:
            url = f"{_DISCOURSE_BASE}/groups/{group_slug}/events.json"
            try:
                resp = self._get(url)
                data = resp.json()
            except Exception as exc:
                logger.info("CNCF community events endpoint unavailable for %s: %s", group_slug, exc)
                return []

        events = data.get("events", data.get("topics", []))
        candidates = []
        for event in events[:20]:
            topic_id = event.get("id") or event.get("topic_id")
            if not topic_id:
                continue
            try:
                candidates.extend(self._scrape_topic(topic_id, event_prefix))
            except Exception as exc:
                logger.debug("Failed to scrape topic %s: %s", topic_id, exc)
        return candidates

    def _scrape_topic(self, topic_id: int, event_prefix: str) -> list[SpeakerCandidate]:
        url = f"{_DISCOURSE_BASE}/t/{topic_id}.json"
        resp = self._get(url)
        data = resp.json()

        title = data.get("title", event_prefix)
        posts = data.get("post_stream", {}).get("posts", [])
        if not posts:
            return []

        first_post = posts[0]
        raw_text = first_post.get("raw", "")
        cooked_html = first_post.get("cooked", "")
        plain = BeautifulSoup(cooked_html, "lxml").get_text(" ", strip=True)
        combined = raw_text + " " + plain

        topic_url = f"{_DISCOURSE_BASE}/t/{topic_id}"
        candidates = []
        for m in _SPEAKER_RE.finditer(combined):
            name = m.group(1).strip()
            if name:
                candidates.append(SpeakerCandidate(
                    name=name,
                    event_name=f"{event_prefix} — {title}",
                    talk_title=title,
                    source_url=topic_url,
                    bio_raw=combined[:2000],
                ))
        return candidates
