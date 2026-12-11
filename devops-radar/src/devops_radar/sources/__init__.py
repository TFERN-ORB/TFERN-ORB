"""Source registry. Each source is a function (cfg, ctx) -> iterable of Job.

Sources are added phase by phase (spec §9). A source that raises is logged and skipped:
one failing source must never kill the run (spec §8).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from devops_radar.config import Config
from devops_radar.models import Job

log = logging.getLogger(__name__)


@dataclass
class SourceContext:
    lookback_days: int
    deep: bool = False
    # Filled in by sources as they run:
    errors: dict[str, str] = field(default_factory=dict)        # per-brand/per-feed errors
    boards_ok: list[tuple[str, str]] = field(default_factory=list)  # (source, employer) fetched OK
    stats: dict[str, int] = field(default_factory=dict)
    # Set by the pipeline to Store.url_seen, so feeds skip pages already in the DB.
    known_url: Callable[[str], bool] = lambda url: False
    # Set by the pipeline to the Store, for sources that keep their own state (X-ray search).
    store: Any = None


SourceFn = Callable[[Config, SourceContext], Iterable[Job]]

# name -> function. Filled in by later phases.
REGISTRY: dict[str, SourceFn] = {}


def register(name: str) -> Callable[[SourceFn], SourceFn]:
    def deco(fn: SourceFn) -> SourceFn:
        REGISTRY[name] = fn
        return fn

    return deco


def enabled_sources(cfg: Config) -> dict[str, SourceFn]:
    out = {}
    for name, fn in REGISTRY.items():
        if not cfg.source_enabled(name):
            continue
        missing = cfg.missing_env(name)
        if missing:
            log.warning("source %s skipped: missing %s", name, ", ".join(missing))
            continue
        out[name] = fn
    return out


def load_all() -> None:
    """Import every source module so its @register runs."""
    from devops_radar.sources import brands, jobboards, search_xray  # noqa: F401
