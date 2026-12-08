"""CLI: radar run-daily | send-digest | recheck | backfill | discover | seed-sample | status."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from radar import clock
from radar.config import DEFAULT_DB, DEFAULT_OUT, Config
from radar.emailer import get_sender
from radar.pipeline import refresh_perfect_flags, run_daily, send_digest
from radar.sample import sample_jobs
from radar.store import Store, utcnow

log = logging.getLogger("radar")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="radar", description="Rachel Job Radar")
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

    add("run-daily", "scrape, score, store; send perfect-match alerts (18:00 UK)", guarded=True)
    add("send-digest", "send the Friday digest (12:00 UK)", guarded=True)
    add("recheck", "re-check liveness of unsent jobs")
    add("backfill", "deep backfill with a wider window")
    sub.add_parser("seed-sample", help="load sample jobs into --db (for demos; refuses the real DB)")
    sub.add_parser("status", help="print DB counts and recent runs")
    d = sub.add_parser("discover", help="probe public ATS APIs to find each brand's job board")
    d.add_argument("--all", action="store_true", help="include brands whose ATS is already known")
    d.add_argument("--brand", action="append", help="only this brand (repeatable)")
    d.add_argument("--json", type=Path, help="also write raw results here")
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
        refresh_perfect_flags(store, cfg)
        print(f"Seeded {store.count()} sample jobs into {args.db}")
        return 0

    if args.cmd == "discover":
        from radar.discover import discover, format_report

        brands = [b for b in cfg.brands
                  if (args.all or b.get("ats", "unknown") == "unknown")
                  and (not args.brand or b["name"] in args.brand)]
        print(f"Probing {len(brands)} brands…", file=sys.stderr)
        results = discover(brands)
        print(format_report(results))
        if args.json:
            args.json.write_text(json.dumps(results, indent=1))
        return 0

    store = Store(args.db)
    try:
        if args.cmd == "status":
            print(json.dumps({
                "jobs": store.count(),
                "live": store.count("status = 'live'"),
                "qualifying": store.count("status = 'live' AND rejected_reason IS NULL"),
                "perfect": store.count("is_perfect_match = 1"),
                "recent_daily": store.recent_runs("daily"),
                "recent_digest": store.recent_runs("digest"),
            }, indent=2, default=str))
            return 0

        sender = get_sender(dry_run, args.out)

        if args.cmd == "run-daily":
            if not force and not clock.is_daily_slot():
                print(f"Not 18:00 in London (it's {clock.london_now():%H:%M}); exiting. Use --force to override.")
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
                print(f"Not Friday 12:00 in London (it's {clock.london_now():%a %H:%M}); exiting. Use --force to override.")
                return 0
            last = store.last_successful_run("digest", dry_run)
            if not force and last and clock.same_london_day(last, utcnow()):
                print("Digest already sent today; exiting.")
                return 0
            result = send_digest(store, cfg, sender, dry_run)
        elif args.cmd == "recheck":
            result = {"note": "liveness checker arrives in phase 9"}
        else:  # pragma: no cover
            raise AssertionError(args.cmd)
        print(json.dumps(result, indent=2, default=str))
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(cli())
