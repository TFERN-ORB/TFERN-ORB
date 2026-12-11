"""UK job-board APIs (spec 5.1 step 3): Adzuna and Reed.

Searches each `title_include` term in London and as UK-remote, with the salary floor.
Every result goes through the same cheap checks as brand boards (role-family title, UK
location, inside the look-back window), then the agency filter. Agency postings are kept
in the DB as rejected, so they are never re-checked or emailed.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any, Iterator, Optional

from devops_radar.config import Config
from devops_radar.filters import apply_agency_filter
from devops_radar.models import Job, normalise_employer
from devops_radar.sources import SourceContext, adzuna, reed, register
from devops_radar.sources.common import is_relevant_location, title_in_family
from devops_radar.sources.http import PoliteSession
from devops_radar.store import utcnow

log = logging.getLogger(__name__)


def brand_index(cfg: Config) -> dict[str, dict[str, Any]]:
    return {normalise_employer(b["name"]): b for b in cfg.brands}


def cheap_ok(job: Job, family: list[str], since) -> bool:
    if not title_in_family(job.title, family):
        return False
    if not (is_relevant_location(job.location_raw) or job.is_uk_remote):
        return False
    return not (job.posted_at and job.posted_at < since)


def finish(job: Job, cfg: Config, brands: dict[str, dict[str, Any]]) -> Job:
    b = brands.get(normalise_employer(job.employer))
    if b:
        job.is_target_brand = True
        job.sector = b.get("sector", job.sector)
    return apply_agency_filter(job, cfg.blocklist)


def _queries(cfg: Config, name: str) -> tuple[dict[str, Any], list[str], list[Optional[str]]]:
    sc = cfg.sources.get(name) or {}
    terms = sc.get("terms") or cfg.criteria["title_include"]
    places = sc.get("locations") or ["London", None]  # None = UK-wide, remote only
    return sc, terms, places


@register("adzuna")
def adzuna_source(cfg: Config, ctx: SourceContext) -> Iterator[Job]:
    sc, terms, places = _queries(cfg, "adzuna")
    session = PoliteSession.from_config(cfg.sources.get("http"))
    family, brands = cfg.criteria["title_family"], brand_index(cfg)
    since = utcnow() - timedelta(days=ctx.lookback_days)
    pages = sc.get("deep_pages", 5) if ctx.deep else sc.get("pages", 2)
    seen: set[str] = set()
    for term in terms:
        for where in places:
            what = term if where else f"{term} remote"
            try:
                for raw in adzuna.search(session, what, where, sc.get("salary_min", cfg.criteria["salary_floor"]),
                                         ctx.lookback_days, pages, what_exclude=sc.get("what_exclude", "")):
                    if str(raw.get("id")) in seen:
                        continue
                    seen.add(str(raw.get("id")))
                    job = adzuna.to_job(raw)
                    if cheap_ok(job, family, since):
                        yield finish(job, cfg, brands)
            except Exception as exc:  # one query failing must not stop the rest
                ctx.errors[f"adzuna:{what}@{where or 'UK'}"] = f"{type(exc).__name__}: {exc}"[:300]
    ctx.stats["adzuna_results"] = len(seen)


@register("reed")
def reed_source(cfg: Config, ctx: SourceContext) -> Iterator[Job]:
    sc, terms, places = _queries(cfg, "reed")
    session = PoliteSession.from_config(cfg.sources.get("http"))
    family, brands = cfg.criteria["title_family"], brand_index(cfg)
    since = utcnow() - timedelta(days=ctx.lookback_days)
    pages = sc.get("deep_pages", 3) if ctx.deep else sc.get("pages", 1)
    seen: set[str] = set()
    details = 0
    for term in terms:
        for where in places:
            kw = term if where else f"{term} remote"
            try:
                for raw in reed.search(session, kw, where, sc.get("distance_miles", 15),
                                       sc.get("minimum_salary", cfg.criteria["salary_floor"]), pages):
                    jid = str(raw.get("jobId"))
                    if jid in seen:
                        continue
                    seen.add(jid)
                    snippet = reed.to_job(raw)
                    if not cheap_ok(snippet, family, since):
                        continue
                    if apply_agency_filter(snippet, cfg.blocklist).rejected_reason:
                        yield finish(snippet, cfg, brands)  # store as rejected; no detail call
                        continue
                    try:
                        full = reed.detail(session, raw["jobId"])
                        details += 1
                    except Exception as exc:
                        log.warning("reed detail %s failed: %s", jid, exc)
                        full = None
                    yield finish(reed.to_job(raw, full), cfg, brands)
            except Exception as exc:
                ctx.errors[f"reed:{kw}@{where or 'UK'}"] = f"{type(exc).__name__}: {exc}"[:300]
    ctx.stats["reed_results"] = len(seen)
    ctx.stats["reed_details"] = details
