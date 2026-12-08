"""Target brands (spec 5.1 step 1): read each brand's own ATS board."""
from __future__ import annotations

import logging
from typing import Iterator

from radar.config import Config
from radar.models import Job
from radar.sources import SourceContext, register
from radar.sources import ashby, greenhouse, lever
from radar.sources.common import is_relevant_location, title_in_family
from radar.sources.http import PoliteSession

log = logging.getLogger(__name__)

# ats value in target_brands.yaml -> (module, region, sources.yaml switch)
FETCHERS = {
    "greenhouse": (greenhouse, None, "greenhouse"),
    "greenhouse_eu": (greenhouse, "eu", "greenhouse"),
    "lever": (lever, None, "lever"),
    "lever_eu": (lever, "eu", "lever"),
    "ashby": (ashby, None, "ashby"),
}


def fetch_brand(session: PoliteSession, brand: dict, family: list[str],
                bad: list[str] | None = None) -> tuple[str, list[Job], int]:
    """Return (source name, relevant UK jobs, total jobs on board). A job that can't be
    parsed is skipped and noted in `bad`; it never sinks the rest of the board."""
    mod, region, _ = FETCHERS[brand["ats"]]
    raws = mod.fetch(session, brand["slug"], region)
    jobs = []
    for raw in raws:
        kw = {"region": region} if mod is lever else {}
        try:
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
            log.warning("brand %s (%s/%s) failed: %s", brand["name"], ats, brand.get("slug"), exc)
            ctx.errors[f"brand:{brand['name']}"] = f"{type(exc).__name__}: {exc}"[:300]
            continue
        if bad:
            log.warning("%s: skipped %d unparseable job(s): %s", brand["name"], len(bad), bad[0])
            ctx.stats["unparseable_jobs"] = ctx.stats.get("unparseable_jobs", 0) + len(bad)
        ctx.boards_ok.append((source, brand["name"]))
        ctx.stats["boards_read"] = ctx.stats.get("boards_read", 0) + 1
        ctx.stats["board_jobs_total"] = ctx.stats.get("board_jobs_total", 0) + total
        log.info("%s: %d jobs on board, %d relevant UK", brand["name"], total, len(jobs))
        yield from jobs
