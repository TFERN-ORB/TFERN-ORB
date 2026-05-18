from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from ..config import Config
from ..models.candidate import SpeakerCandidate
from .base import BaseScraper

logger = logging.getLogger(__name__)

_EVENT_NAME_MAP = {
    "kccnceu2025.sched.com": "KubeCon EU 2025",
    "kccncna2024.sched.com": "KubeCon NA 2024",
    "kccnceu2024.sched.com": "KubeCon EU 2024",
}


class KubeConSchedScraper(BaseScraper):
    name = "kubecon_sched"

    def scrape(self) -> list[SpeakerCandidate]:
        candidates: list[SpeakerCandidate] = []
        for host in self.config.sched_hosts:
            try:
                candidates.extend(self._scrape_host(host))
            except Exception as exc:
                logger.warning("Failed scraping %s: %s", host, exc)
        return candidates

    def _scrape_host(self, host: str) -> list[SpeakerCandidate]:
        event_name = _EVENT_NAME_MAP.get(host, host)
        url = f"https://{host}/list/descriptions"

        headers = {}
        if self.config.sched_cookie:
            headers["Cookie"] = self.config.sched_cookie

        try:
            resp = self._get(url, headers=headers)
        except Exception as exc:
            logger.warning("Could not fetch %s: %s", url, exc)
            return []

        soup = BeautifulSoup(resp.text, "lxml")

        if soup.title and "sign in" in soup.title.text.lower():
            logger.warning("%s requires login — set SCHED_COOKIE env var", host)
            return []

        candidates = []
        sessions = soup.select("div.sched-container-inner")
        logger.info("%s: found %d sessions", host, len(sessions))

        for session in sessions:
            title_el = session.select_one("h3.sched-event-name, a.sched-event-name")
            if not title_el:
                continue
            talk_title = title_el.get_text(strip=True)

            speaker_links = session.select("a.sched-person, span.sched-person a")
            if not speaker_links:
                continue

            description_el = session.select_one("div.sched-event-description")
            description = description_el.get_text(" ", strip=True) if description_el else ""

            for link in speaker_links:
                name = link.get_text(strip=True)
                if not name or len(name) < 3:
                    continue

                speaker_url = link.get("href", "")
                if speaker_url and not speaker_url.startswith("http"):
                    speaker_url = f"https://{host}{speaker_url}"

                bio = self._fetch_speaker_bio(speaker_url) if speaker_url else description

                candidates.append(SpeakerCandidate(
                    name=name,
                    event_name=event_name,
                    talk_title=talk_title,
                    source_url=speaker_url or url,
                    bio_raw=bio,
                ))

        return candidates

    def _fetch_speaker_bio(self, url: str) -> str:
        try:
            resp = self._get(url)
            soup = BeautifulSoup(resp.text, "lxml")
            bio_el = soup.select_one("div.sched-bio, div.profile-description, p.bio")
            location_el = soup.select_one("span.sched-location, .profile-location")
            parts = []
            if bio_el:
                parts.append(bio_el.get_text(" ", strip=True))
            if location_el:
                parts.append(location_el.get_text(strip=True))
            for a in soup.select("a[href*='linkedin.com'], a[href*='github.com'], a[href*='twitter.com']"):
                parts.append(a["href"])
            return " ".join(parts)
        except Exception as exc:
            logger.debug("Could not fetch speaker bio from %s: %s", url, exc)
            return ""
