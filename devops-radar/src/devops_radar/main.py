"""CLI: devops-radar run-daily | send-digest | recheck | backfill | discover | seed-sample | status."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from devops_radar import clock
from devops_radar.config import DEFAULT_DB, DEFAULT_OUT, Config
from devops_radar.emailer import get_sender
from devops_radar.pipeline import refresh_matches, run_daily, send_digest
from devops_radar.sample import sample_jobs
from devops_radar.store import Store, utcnow

log = logging.getLogger("devops_radar")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="devops-radar", description="DevOps Job Radar (Azure: AKS + Terraform)")
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite path (default data/radar.db)")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="dry-run email folder (default out/)")
    p.add_argument("--config", type=Path, default=None, help="config folder (default config/)")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name: str, help_: str, guarded: bool = False) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--dry-run", action="store_true", help="write emails to out/*.html, mark nothing sent")
        if guarded:
            sp.add_argument("--force", action="store_true", help="ignore the UK-time guard")
        return sp

    add("run-daily", "collect, filter, store; send strong-match alerts (07:00 UK)", guarded=True)
    add("send-digest", "send the weekly digest (Tuesday 08:00 UK)", guarded=True)
    add("recheck", "re-check liveness of unsent jobs")
    add("backfill", "deep backfill with a wider window")
    sub.add_parser("seed-sample", help="load sample jobs into --db (for demos; refuses the real DB)")
    sub.add_parser("status", help="print DB counts and recent runs")
    d = sub.add_parser("discover", help="probe public ATS APIs to find each brand's job board")
    d.add_argument("--all", action="store_true", help="include brands whose ATS is already known")
    d.add_argument("--brand", action="append", help="only this brand (repeatable)")
    d.add_argument("--json", type=Path, help="also write raw results here")
    t = sub.add_parser("test-email", help="send a sample digest to ADMIN_EMAIL only (phase 10 check)")
    t.add_argument("--dry-run", action="store_true", help="write it to out/ instead of sending")
    a = sub.add_parser("ats-detect", help="fingerprint the job system behind each unconnected brand's careers site")
    a.add_argument("--all", action="store_true", help="also check brands that already have a reader (accuracy check)")
    a.add_argument("--brand", action="append", help="only this brand (repeatable)")
    a.add_argument("--lookup", type=int, default=0, metavar="N",
                   help="first spend up to N SerpApi searches finding careers URLs for brands without one")
    a.add_argument("--workers", type=int, default=16)
    return p


def cli(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = Config.load(args.config)
    dry_run = getattr(args, "dry_run", False)
    force = getattr(args, "force", False)

    if args.cmd == "seed-sample":
        if args.db.resolve() == DEFAULT_DB.resolve():
            print("Refusing to put sample jobs in the real DB. Pass --db somewhere else.", file=sys.stderr)
            return 2
        store = Store(args.db)
        for job in sample_jobs(clock.london_now().date()):
            store.upsert_seen(job)
        refresh_matches(store, cfg)
        print(f"Seeded {store.count()} sample jobs into {args.db}")
        return 0

    if args.cmd == "discover":
        from devops_radar.discover import discover, format_report

        brands = [b for b in cfg.brands
                  if (args.all or b.get("ats", "unknown") == "unknown")
                  and (not args.brand or b["name"] in args.brand)]
        print(f"Probing {len(brands)} brands…", file=sys.stderr)
        results = discover(brands)
        print(format_report(results))
        if args.json:
            args.json.write_text(json.dumps(results, indent=1))
        return 0

    if args.cmd == "ats-detect":
        return _ats_detect(args, cfg)

    if args.cmd == "test-email":
        return _test_email(args, cfg, dry_run)

    store = Store(args.db)
    try:
        if args.cmd == "status":
            print(json.dumps({
                "jobs": store.count(),
                "live": store.count("status = 'live'"),
                "qualifying": store.count("status = 'live' AND rejected_reason IS NULL"),
                "strong": store.count("is_strong_match = 1"),
                "recent_daily": store.recent_runs("daily"),
                "recent_digest": store.recent_runs("digest"),
            }, indent=2, default=str))
            return 0

        sender = get_sender(dry_run, args.out)

        if args.cmd == "run-daily":
            if not force and not clock.is_daily_slot():
                print(f"Not {clock.DAILY_HOUR:02d}:00 in London (it's {clock.london_now():%H:%M}); exiting. Use --force to override.")
                return 0
            last = store.last_successful_run("daily", dry_run)
            if not force and last and clock.same_london_day(last, utcnow()):
                print("Daily run already done today; exiting.")
                return 0
            result = run_daily(store, cfg, sender, dry_run)
        elif args.cmd == "backfill":
            result = run_daily(store, cfg, sender, dry_run, deep=True)
        elif args.cmd == "send-digest":
            if not force and not clock.is_digest_slot():
                print(f"Not Tuesday {clock.DIGEST_HOUR:02d}:00 in London (it's {clock.london_now():%a %H:%M}); exiting. Use --force to override.")
                return 0
            last = store.last_successful_run("digest", dry_run)
            if not force and last and clock.same_london_day(last, utcnow()):
                print("Digest already sent today; exiting.")
                return 0
            result = send_digest(store, cfg, sender, dry_run)
        elif args.cmd == "recheck":
            result = {"note": "liveness checker arrives in phase 6"}
        else:  # pragma: no cover
            raise AssertionError(args.cmd)
        print(json.dumps(result, indent=2, default=str))
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(cli())


def _ats_detect(args: argparse.Namespace, cfg: Config) -> int:
    from devops_radar import ats_detect as ad
    from devops_radar.sources.http import DEFAULT_UA, PoliteSession

    path = cfg.config_dir / "careers_urls.yaml"
    table = ad.load_careers_table(path)
    brands = [b for b in cfg.brands
              if (args.all or b.get("ats", "unknown") in ("unknown", "custom"))
              and (not args.brand or b["name"] in args.brand)]
    http = cfg.sources.get("http") or {}
    session = PoliteSession(http.get("user_agent", DEFAULT_UA), max(1.0, http.get("per_domain_delay_seconds", 1.0)),
                            http.get("timeout_seconds", 20), retries=1)

    if args.lookup:
        need = [b for b in brands if ad.careers_url_for(b, table)[1] == "none"
                and not (table.get(b["name"]) or {}).get("source") == "search"]
        reserve = int((cfg.sources.get("search_xray") or {}).get("reserve", 15))
        can, acct = ad.spendable_searches(session, reserve)
        n = min(args.lookup, can, len(need))
        print(f"Careers URL lookup: {len(need)} brands need one; spending {n} searches "
              f"({acct.get('total_searches_left')} left, {reserve} kept in reserve).", file=sys.stderr)
        found = ad.lookup_careers_urls(session, need, {k: (v or {}).get("hint", "") for k, v in table.items()}, n)
        for name, entry in found.items():
            table[name] = {**(table.get(name) or {}), **entry}
        ad.save_careers_table(path, table)
        print(f"Saved {sum(1 for e in found.values() if e.get('url'))}/{len(found)} URLs to {path}", file=sys.stderr)

    print(f"Detecting the job system for {len(brands)} brands…", file=sys.stderr)
    rows = ad.run_detection(brands, table, session, workers=args.workers)
    paths = ad.write_report(rows, args.out, clock.london_now().date())
    print(ad.format_summary(rows))
    print("\nReport: " + ", ".join(str(p) for p in paths.values()))
    return 0


def _test_email(args: argparse.Namespace, cfg: Config, dry_run: bool) -> int:
    """Render a digest from sample jobs in a throwaway DB and send it to ADMIN_EMAIL only.
    Needs mail credentials but not the go-live switch: only ADMIN_EMAIL receives it."""
    import tempfile

    from devops_radar.emailer import DryRunSender, live_sender, render_digest, test_email
    from devops_radar.pipeline import build_digest

    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "sample.db")
        for job in sample_jobs(clock.london_now().date()):
            store.upsert_seen(job)
        refresh_matches(store, cfg)
        email = test_email(render_digest(build_digest(store, cfg)))
        store.close()
    sender = DryRunSender(args.out) if dry_run else live_sender()
    print(f"Test email to {', '.join(email.to)}: {sender.send(email)}")
    return 0
