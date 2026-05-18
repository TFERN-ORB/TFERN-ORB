from __future__ import annotations

import logging

from .config import Config
from .database import (
    get_last_youtube_run,
    get_unsent_candidates,
    init_db,
    log_run,
    mark_candidates_sent,
    upsert_candidate,
)
from .email.sender import DigestSender
from .enrichment.contact import extract_email, extract_twitter
from .enrichment.github import extract_github, search_github
from .enrichment.linkedin import extract_linkedin, search_url as linkedin_search_url
from .filters.uk_filter import is_uk_speaker
from .scrapers.cncf_community import CNCFCommunityScraper
from .scrapers.kubecon_sched import KubeConSchedScraper
from .scrapers.meetup import CloudNativeLondonScraper, LKUGScraper
from .scrapers.platform_engineering import PlatformEngineeringScraper
from .scrapers.youtube_cncf import YouTubeCNCFScraper

logger = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.sender = DigestSender(config)
        init_db(config.db_path)

    def run(self, force_send: bool = False) -> dict:
        scrapers = [
            KubeConSchedScraper(self.config),
            LKUGScraper(self.config),
            CloudNativeLondonScraper(self.config),
            CNCFCommunityScraper(self.config),
            PlatformEngineeringScraper(self.config),
            self._build_youtube_scraper(),
        ]

        total_new = 0

        for scraper in scrapers:
            logger.info("Running scraper: %s", scraper.name)
            raw_candidates = []
            try:
                raw_candidates = scraper.scrape()
            except Exception as exc:
                logger.error("Scraper %s failed: %s", scraper.name, exc)
                log_run(self.config.db_path, scraper.name, 0, "error", str(exc))
                continue

            new_from_scraper = 0
            for candidate in raw_candidates:
                if not is_uk_speaker(candidate):
                    continue

                self._enrich(candidate)

                is_new = upsert_candidate(self.config.db_path, candidate)
                if is_new:
                    new_from_scraper += 1
                    total_new += 1

            log_run(self.config.db_path, scraper.name, new_from_scraper, "ok")
            logger.info("Scraper %s: %d new UK candidates", scraper.name, new_from_scraper)

        unsent = get_unsent_candidates(self.config.db_path)
        if unsent and (total_new > 0 or force_send):
            try:
                self.sender.send_digest(unsent)
                mark_candidates_sent(self.config.db_path, [c.dedup_key for c in unsent])
                logger.info("Digest sent: %d candidates", len(unsent))
            except Exception as exc:
                logger.error("Failed to send digest email: %s", exc)

        return {
            "total_new": total_new,
            "digest_sent": bool(unsent and (total_new > 0 or force_send)),
            "unsent_remaining": 0 if (total_new > 0 or force_send) else len(unsent),
        }

    def _enrich(self, candidate) -> None:
        bio = candidate.bio_raw

        linkedin = extract_linkedin(bio)
        if not linkedin:
            linkedin = linkedin_search_url(candidate.name)
        candidate.linkedin_url = linkedin

        github_url, confidence = extract_github(bio)
        if not github_url and self.config.github_token:
            github_url, confidence = search_github(candidate.name, self.config.github_token)
        candidate.github_url = github_url
        candidate.github_confidence = confidence

        candidate.email = extract_email(bio)
        candidate.twitter_handle = extract_twitter(bio)

    def _build_youtube_scraper(self) -> YouTubeCNCFScraper:
        scraper = YouTubeCNCFScraper(self.config)
        last_run = get_last_youtube_run(self.config.db_path)
        if last_run:
            scraper.set_published_after(last_run)
        return scraper
