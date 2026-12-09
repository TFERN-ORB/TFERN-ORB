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
        """Send a request politely. Pass secrets via `params`/`auth`, never inside `url`:
        error messages carry only the URL without its query string, so keys never reach
        logs or the runs table (which is committed to git)."""
        host = urlparse(url).netloc
        shown = url.split("?", 1)[0]
        err: Exception = RuntimeError(f"no attempt made: {shown}")
        for attempt in range(self.retries + 1):
            with self._wait(host):
                gap = self.delay - (time.monotonic() - self._last.get(host, 0))
                if gap > 0:
                    time.sleep(gap)
                try:
                    r = self.s.request(method, url, timeout=self.timeout, **kw)
                except requests.RequestException as exc:
                    r, err = None, requests.ConnectionError(f"{type(exc).__name__} {shown}")
                finally:
                    self._last[host] = time.monotonic()
            if r is not None:
                if r.status_code in (404, 410):
                    raise NotFound(f"{r.status_code} {shown}")
                if r.status_code < 500 and r.status_code != 429:
                    if r.status_code >= 400:
                        raise requests.HTTPError(f"{r.status_code} {shown}")
                    return r
                err = requests.HTTPError(f"{r.status_code} {shown}")
            if attempt < self.retries:
                back = 2 ** attempt * max(self.delay, 0.5)
                log.debug("retry %s in %.1fs (%s)", shown, back, err)
                time.sleep(back)
        raise err

    def get_json(self, url: str, **kw: Any) -> Any:
        return self.request("GET", url, **kw).json()

    def post_json(self, url: str, body: Any, **kw: Any) -> Any:
        return self.request("POST", url, json=body, **kw).json()
