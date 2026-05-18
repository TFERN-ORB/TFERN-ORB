from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..config import Config
from ..models.candidate import SpeakerCandidate

logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    name: str = "base"

    def __init__(self, config: Config) -> None:
        self.config = config
        self.session = self._build_session()

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        session.headers.update({
            "User-Agent": self.config.user_agent,
            "Accept-Language": "en-GB,en;q=0.9",
        })
        return session

    def _get(self, url: str, **kwargs) -> requests.Response:
        time.sleep(self.config.request_delay_seconds)
        resp = self.session.get(url, timeout=15, **kwargs)
        resp.raise_for_status()
        return resp

    @abstractmethod
    def scrape(self) -> list[SpeakerCandidate]:
        ...
