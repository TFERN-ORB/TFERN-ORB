from __future__ import annotations

import logging

from bs4 import BeautifulSoup

from ..models.candidate import SpeakerCandidate
from .base import BaseScraper

logger = logging.getLogger(__name__)

_BASE_URL = "https://platformengineering.org"
_EVENTS_URL = f"{_BASE_URL}/events"

SELECTORS = {
    "event_cards": "a.event-card, div.event-item a, article.event a",
    "speaker_section": "div.speaker, section.speakers .speaker-card, div.speaker-info",
    "speaker_name": "h3, h4, .speaker-name, strong",
    "speaker_bio": "p, .bio, .description",
}


class PlatformEngineeringScraper(BaseScraper):
    name = "platform_engineering"

    def scrape(self) -> list[SpeakerCandidate]:
        try:
            resp = self._get(_EVENTS_URL)
        except Exception as exc:
            logger.warning("Could not fetch platformengineering.org/events: %s", exc)
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        event_links = self._extract_event_links(soup)
        logger.info("platform_engineering: found %d event links", len(event_links))

        candidates = []
        for url in event_links[:15]:
            try:
                candidates.extend(self._scrape_event(url))
            except Exception as exc:
                logger.debug("Failed scraping PE event %s: %s", url, exc)
        return candidates

    def _extract_event_links(self, soup: BeautifulSoup) -> list[str]:
        links = set()
        for selector in SELECTORS["event_cards"].split(", "):
            for a in soup.select(selector):
                href = a.get("href", "")
                if href:
                    if not href.startswith("http"):
                        href = f"{_BASE_URL}{href}"
                    links.add(href)
        return list(links)

    def _scrape_event(self, url: str) -> list[SpeakerCandidate]:
        resp = self._get(url)
        soup = BeautifulSoup(resp.text, "lxml")

        title_el = soup.select_one("h1, h2.event-title")
        event_title = title_el.get_text(strip=True) if title_el else url

        candidates = []
        for selector in SELECTORS["speaker_section"].split(", "):
            for card in soup.select(selector):
                name = self._extract_text(card, SELECTORS["speaker_name"])
                if not name or len(name) < 3:
                    continue
                bio = self._extract_text(card, SELECTORS["speaker_bio"])
                links = " ".join(a.get("href", "") for a in card.select("a[href]"))
                candidates.append(SpeakerCandidate(
                    name=name,
                    event_name=f"Platform Engineering — {event_title}",
                    talk_title=event_title,
                    source_url=url,
                    bio_raw=(bio + " " + links).strip(),
                ))

        return candidates

    def _extract_text(self, parent: BeautifulSoup, selector: str) -> str:
        for sel in selector.split(", "):
            el = parent.select_one(sel)
            if el:
                return el.get_text(strip=True)
        return ""
