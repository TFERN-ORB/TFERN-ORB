"""Polite HTTP: clear User-Agent, ~1 request/second per domain, retries with backoff (spec §8)."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any
from urllib.parse import urlparse

import requests

log = logging.getLogger(__name__)

DEFAULT_UA = "RachelJobRadar/0.1 (personal job search; contact via repo owner)"


class NotFound(Exception):
    """404/410 — the board or job does not exist."""


class PoliteSession:
    def __init__(self, user_agent: str = DEFAULT_UA, delay: float = 1.0, timeout: float = 20,
                 retries: int = 3):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept": "application/json, */*"})
        self.delay, self.timeout, self.retries = delay, timeout, retries
        self._last: dict[str, float] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    @classmethod
    def from_config(cls, http_cfg: dict[str, Any] | None) -> "PoliteSession":
        h = http_cfg or {}
        return cls(h.get("user_agent", DEFAULT_UA), h.get("per_domain_delay_seconds", 1.0),
                   h.get("timeout_seconds", 20), h.get("retries", 3))

    def _wait(self, host: str) -> threading.Lock:
        with self._guard:
            lock = self._locks.setdefault(host, threading.Lock())
        return lock

    def request(self, method: str, url: str, **kw: Any) -> requests.Response:
        host = urlparse(url).netloc
        for attempt in range(self.retries + 1):
            with self._wait(host):
                gap = self.delay - (time.monotonic() - self._last.get(host, 0))
                if gap > 0:
                    time.sleep(gap)
                try:
                    r = self.s.request(method, url, timeout=self.timeout, **kw)
                except requests.RequestException as exc:
                    r, err = None, exc
                finally:
                    self._last[host] = time.monotonic()
            if r is not None:
                if r.status_code in (404, 410):
                    raise NotFound(f"{r.status_code} {url}")
                if r.status_code < 500 and r.status_code != 429:
                    r.raise_for_status()
                    return r
                err = requests.HTTPError(f"{r.status_code} {url}")
            if attempt < self.retries:
                back = 2 ** attempt * max(self.delay, 0.5)
                log.debug("retry %s in %.1fs (%s)", url, back, err)
                time.sleep(back)
        raise err  # type: ignore[misc]

    def get_json(self, url: str, **kw: Any) -> Any:
        return self.request("GET", url, **kw).json()

    def post_json(self, url: str, body: Any, **kw: Any) -> Any:
        return self.request("POST", url, json=body, **kw).json()
