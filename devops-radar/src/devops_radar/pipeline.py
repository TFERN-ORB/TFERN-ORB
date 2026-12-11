"""The daily run, the Tuesday digest and their steps (SPEC.md §5)."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from devops_radar.clock import london_now
from devops_radar.config import Config
from devops_radar.emailer import Digest, Sender, render_alert, render_digest
from devops_radar.filters import apply_rule_filter, is_strong_match
from devops_radar.matching import evaluate
from devops_radar.models import normalise_employer
from devops_radar.sources import SourceContext, enabled_sources, load_all

load_all()
from devops_radar.store import Store, utcnow

log = logging.getLogger(__name__)


def collect(store: Store, cfg: Config, ctx: SourceContext) -> tuple[dict, dict]:
    """5.1: run every enabled source; upsert what they return. Errors are per source."""
    counts: dict[str, dict[str, int]] = {}
    errors: dict[str, str] = {}
    seen_ids: set[str] = set()
    for name, fn in enabled_sources(cfg).items():
        seen = new = 0
        try:
            for job in fn(cfg, ctx):
                stored, is_new = store.upsert_seen(apply_rule_filter(job, cfg.criteria))
                seen_ids.add(stored.id)
                seen += 1
                new += int(is_new)
        except Exception as exc:  # one source must never kill the run
            log.exception("source %s failed", name)
            errors[name] = f"{type(exc).__name__}: {exc}"[:500]
        counts[name] = {"seen": seen, "new": new}
    errors.update(ctx.errors)
    closed = sum(store.close_missing(src, emp, seen_ids) for src, emp in ctx.boards_ok)
    counts["_closed_on_boards"] = {"closed": closed}
    counts["_stats"] = dict(ctx.stats)
    return counts, errors


def refresh_matches(store: Store, cfg: Config) -> int:
    """Re-judge every role that isn't closed (matching.evaluate: title, agency, AKS/Terraform
    evidence, AWS/GCP, location, pay, contract), then its strong-match flag. Rules changed in
    config apply to everything stored. Returns how many live roles are strong matches."""
    n = 0
    for job in store.query("status != 'closed'"):
        before = job.model_dump()
        evaluate(job, cfg)
        job.is_strong_match = is_strong_match(job, cfg.criteria)
        n += int(job.is_strong_match and job.status == "live")
        if job.model_dump() != before:
            store.save(job)
    return n


def send_alerts(store: Store, sender: Sender, dry_run: bool) -> list[str]:
    """5.7: one combined email for all new strong matches."""
    jobs = store.pending_alerts()
    if not jobs:
        return []
    where = sender.send(render_alert(jobs))
    log.info("alert for %d job(s) -> %s", len(jobs), where)
    if not dry_run:
        store.mark([j.id for j in jobs], "alert_sent_at")
    return [where]


def run_daily(store: Store, cfg: Config, sender: Sender, dry_run: bool, deep: bool = False) -> dict:
    kind = "backfill" if deep else "daily"
    run_id = store.start_run(kind, dry_run)
    days = cfg.criteria["deep_backfill_days" if deep else "lookback_days"]
    counts, errors = collect(store, cfg, SourceContext(lookback_days=days, deep=deep,
                                                          known_url=store.url_seen, store=store))
    # Phases 7–9 slot in here: normalise -> dedupe -> rule filter -> classify -> liveness.
    strong = refresh_matches(store, cfg)
    sent = send_alerts(store, sender, dry_run)
    total_seen = sum(c.get("seen", 0) for c in counts.values())
    summary = {
        "sources": counts, "total_seen": total_seen, "strong_live": strong,
        "alerts": sent, "jobs_in_db": store.count(),
    }
    store.finish_run(run_id, ok=not errors, counts=summary, errors=errors)
    summary["errors"] = errors
    return summary


def quiet_brands(store: Store, cfg: Config, since: datetime) -> list[str]:
    """Target brands we actually read (ATS with a reader) that produced nothing new since `since`."""
    active = {normalise_employer(e) for e in store.employers_seen_since(since)}
    from devops_radar.sources.brands import FETCHERS

    return [
        b["name"] for b in cfg.brands
        if b.get("ats") in FETCHERS and normalise_employer(b["name"]) not in active
    ]


def build_digest(store: Store, cfg: Config, today: date | None = None) -> Digest:
    """5.8: strong matches first, then by fit; capped."""
    c = cfg.criteria
    today = today or london_now().date()
    cands = store.digest_candidates(c["digest_min_fit_score"])
    shown = cands[: c["digest_cap"]]
    return Digest(
        today=today,
        strong=[j for j in shown if j.is_strong_match],
        matches=[j for j in shown if not j.is_strong_match],
        closing=store.closing_soon(today, c["closing_soon_days"]),
        quiet_brands=quiet_brands(store, cfg, utcnow() - timedelta(days=7)),
        total=len(cands),
    )


def send_digest(store: Store, cfg: Config, sender: Sender, dry_run: bool) -> dict:
    run_id = store.start_run("digest", dry_run)
    # Phase 9: re-check liveness of every candidate here before building.
    refresh_matches(store, cfg)
    digest = build_digest(store, cfg)
    if digest.shown == 0 and not dry_run:
        # Never send an empty email.
        summary = {"strong": 0, "matches": 0, "output": "nothing to send"}
        store.finish_run(run_id, ok=True, counts=summary, errors={})
        return summary
    where = sender.send(render_digest(digest))
    if not dry_run:
        store.mark(digest.job_ids, "digest_sent_at")
    summary = {
        "strong": len(digest.strong), "matches": len(digest.matches),
        "more": digest.total - digest.shown, "closing_soon": len(digest.closing),
        "quiet_brands": len(digest.quiet_brands), "output": where,
    }
    store.finish_run(run_id, ok=True, counts=summary, errors={})
    return summary

