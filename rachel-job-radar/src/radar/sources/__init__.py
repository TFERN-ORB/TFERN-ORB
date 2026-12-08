"""Source registry. Each source is a function (cfg, ctx) -> iterable of Job.

Sources are added phase by phase (spec §9). A source that raises is logged and skipped:
one failing source must never kill the run (spec §8).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Iterable

from radar.config import Config
from radar.models import Job

log = logging.getLogger(__name__)


@dataclass
class SourceContext:
    lookback_days: int
    deep: bool = False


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
