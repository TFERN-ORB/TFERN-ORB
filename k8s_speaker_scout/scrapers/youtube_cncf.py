from __future__ import annotations

import logging
import re

from ..models.candidate import SpeakerCandidate
from .base import BaseScraper

logger = logging.getLogger(__name__)

_CHANNEL_ID = "UCvqbFHwN-nwalWPjPUKpvTA"
_YT_API_BASE = "https://www.googleapis.com/youtube/v3"
_SPEAKER_RE = re.compile(r'[Ss]peakers?:\s*(.+)', re.MULTILINE)
_MAX_RESULTS = 50


class YouTubeCNCFScraper(BaseScraper):
    name = "youtube_cncf"

    def scrape(self) -> list[SpeakerCandidate]:
        if not self.config.youtube_api_key:
            logger.info("YOUTUBE_API_KEY not set — skipping YouTube scraper")
            return []

        video_ids = self._search_videos()
        if not video_ids:
            return []

        return self._fetch_candidates(video_ids)

    def _search_videos(self) -> list[str]:
        params = {
            "channelId": _CHANNEL_ID,
            "q": "kubernetes uk",
            "type": "video",
            "part": "snippet",
            "maxResults": _MAX_RESULTS,
            "key": self.config.youtube_api_key,
        }

        if hasattr(self, "_published_after") and self._published_after:
            params["publishedAfter"] = self._published_after

        try:
            resp = self._get(f"{_YT_API_BASE}/search", params=params)
            items = resp.json().get("items", [])
            return [item["id"]["videoId"] for item in items if item.get("id", {}).get("videoId")]
        except Exception as exc:
            logger.warning("YouTube search failed: %s", exc)
            return []

    def _fetch_candidates(self, video_ids: list[str]) -> list[SpeakerCandidate]:
        candidates = []
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i + 50]
            try:
                resp = self._get(
                    f"{_YT_API_BASE}/videos",
                    params={"id": ",".join(batch), "part": "snippet", "key": self.config.youtube_api_key},
                )
                for item in resp.json().get("items", []):
                    snippet = item.get("snippet", {})
                    video_id = item.get("id", "")
                    title = snippet.get("title", "")
                    description = snippet.get("description", "")
                    tags = " ".join(snippet.get("tags", []))
                    combined = f"{description} {tags}"

                    for m in _SPEAKER_RE.finditer(description):
                        for speaker_raw in m.group(1).split(","):
                            name = speaker_raw.strip().split("\n")[0].strip()
                            name = re.sub(r'\s*[,\-–]\s*.*', '', name).strip()
                            if 3 < len(name) < 60:
                                candidates.append(SpeakerCandidate(
                                    name=name,
                                    event_name="KubeCon / CNCF (YouTube)",
                                    talk_title=title,
                                    source_url=f"https://www.youtube.com/watch?v={video_id}",
                                    bio_raw=combined[:2000],
                                ))
            except Exception as exc:
                logger.warning("YouTube video fetch failed: %s", exc)

        return candidates

    def set_published_after(self, iso_timestamp: str) -> None:
        self._published_after = iso_timestamp
