"""Target brands (spec 5.1 step 1): read each brand's own careers system.

Every reader module offers:
  fetch(session, board_id, region) -> list of raw postings
  to_job(raw, employer, sector, **kw) -> Job
and optionally:
  list_fields(raw) -> (title, location or None)   cheap pre-check before any detail call
  detail(session, board_id, key) -> dict           extra call for the full description
"""
from __future__ import annotations

import inspect
import logging
from functools import partial
from typing import Iterator

from devops_radar.config import Config
from devops_radar.models import Job
from devops_radar.sources import SourceContext, register
from devops_radar.sources import (ashby, greenhouse, lever, oracle, personio, recruitee, smartrecruiters,
                           successfactors, teamtailor, workable, workday)
from devops_radar.sources.common import is_relevant_location, title_in_family
from devops_radar.sources.http import PoliteSession

log = logging.getLogger(__name__)

# ats value in target_brands.yaml -> (module, region, sources.yaml switch)
FETCHERS = {
    "greenhouse": (greenhouse, None, "greenhouse"),
    "greenhouse_eu": (greenhouse, "eu", "greenhouse"),
    "lever": (lever, None, "lever"),
    "lever_eu": (lever, "eu", "lever"),
    "ashby": (ashby, None, "ashby"),
    "smartrecruiters": (smartrecruiters, None, "smartrecruiters"),
    "workday": (workday, None, "workday"),
    "workable": (workable, None, "workable"),
    "teamtailor": (teamtailor, None, "teamtailor"),
    "personio": (personio, None, "personio"),
    "recruitee": (recruitee, None, "recruitee"),
    "successfactors": (successfactors, None, "successfactors"),
    "oracle": (oracle, None, "oracle"),
}



def board_id(brand: dict) -> str:
    """The brand's `url` where the ATS needs one (Workday, Teamtailor, Oracle...), else its slug."""
    return brand.get("url") or brand["slug"]


def _kwargs(mod, session: PoliteSession, bid: str, region) -> dict:
    params = inspect.signature(mod.to_job).parameters
    kw = {}
    if "region" in params:
        kw["region"] = region
    if "get_detail" in params:
        kw["get_detail"] = partial(mod.detail, session, bid)
    if "board_url" in params:
        kw["board_url"] = bid
    return kw


def fetch_brand(session: PoliteSession, brand: dict, family: list[str],
                bad: list[str] | None = None) -> tuple[str, list[Job], int]:
    """Return (source name, relevant UK jobs, total postings read). A posting that can't be
    parsed is skipped and noted in `bad`; it never sinks the rest of the board."""
    mod, region, _ = FETCHERS[brand["ats"]]
    bid = board_id(brand)
    raws = mod.fetch(session, bid, region)
    kw = _kwargs(mod, session, bid, region)
    pre = getattr(mod, "list_fields", None)
    jobs = []
    for raw in raws:
        try:
            if pre:  # cheap check first: skips detail calls for irrelevant postings
                title, loc = pre(raw)
                if not title_in_family(title, family):
                    continue
                if loc is not None and not is_relevant_location(loc):
                    continue
            job = mod.to_job(raw, brand["name"], brand.get("sector", "unknown"), **kw)
        except Exception as exc:
            if bad is not None:
                bad.append(f"{brand['name']}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        if not is_relevant_location(job.location_raw):
            continue
        if not title_in_family(job.title, family):
            continue
        jobs.append(job)
    return mod.__name__.rsplit(".", 1)[-1], jobs, len(raws)


@register("target_brands")
def target_brands(cfg: Config, ctx: SourceContext) -> Iterator[Job]:
    session = PoliteSession.from_config(cfg.sources.get("http"))
    family = cfg.criteria["title_family"]
    for brand in cfg.brands:
        ats = brand.get("ats")
        if ats not in FETCHERS or not cfg.source_enabled(FETCHERS[ats][2]):
            continue
        bad: list[str] = []
        try:
            source, jobs, total = fetch_brand(session, brand, family, bad)
        except Exception as exc:  # one brand failing must not stop the others
            log.warning("brand %s (%s/%s) failed: %s", brand["name"], ats, board_id(brand), exc)
            ctx.errors[f"brand:{brand['name']}"] = f"{type(exc).__name__}: {exc}"[:300]
            continue
        if bad:
            log.warning("%s: skipped %d unparseable job(s): %s", brand["name"], len(bad), bad[0])
            ctx.stats["unparseable_jobs"] = ctx.stats.get("unparseable_jobs", 0) + len(bad)
        if not getattr(FETCHERS[ats][0], "PARTIAL", False):
            ctx.boards_ok.append((source, brand["name"]))  # whole board read: absent = closed
        ctx.stats["boards_read"] = ctx.stats.get("boards_read", 0) + 1
        ctx.stats["board_jobs_total"] = ctx.stats.get("board_jobs_total", 0) + total
        log.info("%s: %d postings read, %d relevant UK", brand["name"], total, len(jobs))
        yield from jobs
