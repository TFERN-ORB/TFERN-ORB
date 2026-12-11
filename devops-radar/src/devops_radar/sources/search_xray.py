"""X-ray search (spec 5.1 step 2): find employers that are not on the brand list.

Google (through SerpApi) is asked for job pages on the public ATS domains, e.g.
    site:jobs.lever.co "account manager" OR "account director" London
Each hit names a job board (ATS + board slug). We do not trust the search snippet: the
whole board is then read through the same reader the target brands use, so every job
comes with its full description, location and pay, and the board's other relevant roles
come along too. Jobs keep their ATS as `source` (the employer's own record) and carry
`raw_json.found_via = "search_xray"`.

Boards found are remembered in `xray_boards` and re-read free of charge on later runs for
`reread_board_days`, so a search keeps paying off after the day it ran.

Budget (free plan: 250 searches a month, renewing on the account's own date):
- SerpApi's account endpoint (free) says how many searches are left and when the plan renews.
  Spread evenly: searches today = (left - reserve) / days until renewal, capped per run.
- Searches already made today (London day) count against today's share, so re-running the
  daily job by hand does not spend more. Every search is logged in `xray_searches`; the
  local log also caps the trailing 30 days at `monthly_budget` in case the account call fails.
- Queries rotate: each run takes the ones that ran longest ago (never-run first).

Notes from testing (December 2026): Google drops the `site:` filter (returns Indeed,
Glassdoor…) when the query wraps the ORs in brackets and adds a past-week filter, so queries
use one `site:` and bare ORs, with the past-month filter. Off-domain results are ignored.
"""
from __future__ import annotations

import html as htmlmod
import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterator, Optional
from urllib.parse import urlparse

from devops_radar import clock
from devops_radar.config import Config
from devops_radar.models import Job
from devops_radar.sources import SourceContext, register, serpapi
from devops_radar.sources.brands import FETCHERS, fetch_brand
from devops_radar.sources.common import title_in_family
from devops_radar.sources.http import PoliteSession
from devops_radar.sources.jobboards import brand_index, finish
from devops_radar.store import utcnow

log = logging.getLogger(__name__)


# --- URL -> (ats, board) -----------------------------------------------------------------
_GH = re.compile(r"^(?:job-)?boards(\.eu)?\.greenhouse\.io$")
_LEVER = re.compile(r"^jobs(\.eu)?\.lever\.co$")
_WORKDAY = re.compile(r"^([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com$")
_TEAMTAILOR = re.compile(r"^([a-z0-9-]+)\.teamtailor\.com$")
_LOCALE = re.compile(r"^[a-z]{2}-[A-Z]{2}$")
_SLUG = re.compile(r"^[A-Za-z0-9_.-]+$")


def parse_ats_url(url: str) -> Optional[tuple[str, str]]:
    """Job-page URL -> (ats key as in brands.FETCHERS, board id), or None if it is not a job
    page on a board we can read. The board id is a slug, or the board URL for Workday and
    Teamtailor (as in target_brands.yaml)."""
    u = urlparse(url.strip())
    host = (u.hostname or "").lower()
    parts = [p for p in u.path.split("/") if p]
    if m := _GH.match(host):
        # /{slug}/jobs/{id}; the embed form is /embed/job_app?for={slug}&token={id}
        if len(parts) >= 3 and parts[1] == "jobs" and parts[2].isdigit() and _SLUG.match(parts[0]):
            return ("greenhouse_eu" if m.group(1) else "greenhouse"), parts[0].lower()
        return None
    if m := _LEVER.match(host):
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-f-]{36}", parts[1]) and _SLUG.match(parts[0]):
            return ("lever_eu" if m.group(1) else "lever"), parts[0].lower()
        return None
    if host == "jobs.ashbyhq.com":
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-f-]{36}", parts[1]):
            return "ashby", parts[0]          # Ashby slugs are case-sensitive in the API
        return None
    if host == "apply.workable.com":
        if len(parts) >= 3 and parts[1] == "j" and parts[0] != "api":
            return "workable", parts[0].lower()
        return None
    if m := _WORKDAY.match(host):
        parts = [p for p in parts if not _LOCALE.match(p)]
        if len(parts) >= 3 and parts[1] == "job":
            return "workday", f"https://{host}/{parts[0]}"
        return None
    if m := _TEAMTAILOR.match(host):
        if len(parts) >= 2 and parts[0] == "jobs" and re.match(r"\d+", parts[1]):
            return "teamtailor", f"https://{host}"
        return None
    return None


def _canon(ats: str, board: str) -> tuple[str, str]:
    """Compare boards across region variants and URL spellings."""
    family = FETCHERS[ats][2] if ats in FETCHERS else ats
    b = board.lower().rstrip("/")
    if family == "workday":
        u = urlparse(b)
        site = [p for p in u.path.split("/") if p and not re.fullmatch(r"[a-z]{2}-[a-z]{2}", p)]
        b = f"{u.netloc}/{site[0] if site else ''}"
    elif "://" in b:
        b = urlparse(b).netloc
    return family, b


def target_boards(cfg: Config) -> set[tuple[str, str]]:
    out = set()
    for b in cfg.brands:
        if b.get("ats") in FETCHERS and (b.get("url") or b.get("slug")):
            out.add(_canon(b["ats"], b.get("url") or b["slug"]))
    return out


# --- employer names -------------------------------------------------------------------
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_NOISE = re.compile(r"^(jobs|careers?|job board|current openings|open positions|vacancies)$", re.I)


def pretty_slug(board: str) -> str:
    s = urlparse(board).netloc.split(".")[0] if "://" in board else board
    return re.sub(r"[-_]+", " ", s).strip().title() or board


def clean_title(t: str) -> Optional[str]:
    """'Strava Jobs' -> 'Strava'; 'Careers at Zen Educate' -> 'Zen Educate'."""
    t = re.sub(r"\s+", " ", htmlmod.unescape(t)).strip()
    t = re.sub(r"^(jobs|careers|vacancies|current openings|open positions)\s+(at|@|with)\s+", "", t, flags=re.I)
    for part in re.split(r"\s+[-|–—]\s+", t):
        part = re.sub(r"\s+(jobs|careers?|career site|job board|vacancies)$", "", part.strip(), flags=re.I)
        if part and not _NOISE.match(part):
            return part.strip()
    return None


def board_employer(session: PoliteSession, ats: str, board: str) -> str:
    """The employer's own name for a board (one free call), else the slug tidied up."""
    try:
        if ats in ("greenhouse", "greenhouse_eu"):
            host = "https://boards-api.eu.greenhouse.io" if ats.endswith("_eu") else "https://boards-api.greenhouse.io"
            name = session.get_json(f"{host}/v1/boards/{board}").get("name")
        elif ats == "workable":
            name = session.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{board}").get("name")
        elif ats in ("lever", "lever_eu", "ashby", "teamtailor"):
            page = {"lever": f"https://jobs.lever.co/{board}", "lever_eu": f"https://jobs.eu.lever.co/{board}",
                    "ashby": f"https://jobs.ashbyhq.com/{board}"}.get(ats, board)
            m = _TITLE.search(session.request("GET", page).text)
            name = clean_title(m.group(1)) if m else None
        else:  # workday pages are all JavaScript
            name = None
    except Exception as exc:
        log.info("no name for %s/%s: %s", ats, board, exc)
        name = None
    return (name or "").strip() or pretty_slug(board)


# --- queries and budget ---------------------------------------------------------------------
def build_queries(sc: dict[str, Any]) -> list[str]:
    """Every site x term group x place, interleaved so that consecutive queries differ in both
    site and group: a day's run covers several job titles on several job sites."""
    sites, groups = sc["sites"], sc["term_groups"]
    places = sc.get("places") or ["London"]
    out = []
    for shift in range(len(groups)):
        for i, site in enumerate(sites):
            terms = " OR ".join(f'"{t}"' for t in groups[(i + shift) % len(groups)])
            for place in places:
                out.append(f"site:{site} {terms} {place}")
    return out


def pick_queries(queries: list[str], last_ran: dict[str, str], n: int) -> list[str]:
    """The n queries that ran longest ago; never-run first, then config order."""
    order = {q: i for i, q in enumerate(queries)}
    return sorted(queries, key=lambda q: (last_ran.get(q, ""), order[q]))[:max(n, 0)]


def search_allowance(sc: dict[str, Any], account: Optional[dict[str, Any]], used_today: int,
                     used_30d: int, today: date, deep: bool) -> tuple[int, dict[str, Any]]:
    """How many searches this run may make, and the figures behind it (for the runs table)."""
    reserve = int(sc.get("reserve", 15))
    local_left = int(sc.get("monthly_budget", 250)) - used_30d
    if account and account.get("total_searches_left") is not None:
        left = min(int(account["total_searches_left"]), local_left)
        try:
            renew = date.fromisoformat(str(account.get("plan_renewal_date")))
            days = max(1, (renew - today).days)
        except ValueError:
            days = 30
    else:
        left, days = local_left, 30
    spendable = max(0, left - reserve)
    per_day = spendable // days
    if deep:
        n = min(int(sc.get("deep_max_searches", 24)), spendable)
    else:
        n = min(int(sc.get("max_searches_per_run", 8)), per_day - used_today)
    n = max(0, n)
    return n, {"left": left, "reserve": reserve, "days_to_renewal": days, "per_day": per_day,
               "used_today": used_today, "allowed_this_run": n}


def _london_midnight_utc(now: datetime) -> datetime:
    ln = clock.london_now(now)
    return ln.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


# --- the source ---------------------------------------------------------------------------
@register("search_xray")
def search_xray(cfg: Config, ctx: SourceContext) -> Iterator[Job]:
    sc = cfg.sources.get("search_xray") or {}
    store = ctx.store
    if store is None:
        raise RuntimeError("search_xray needs ctx.store (its search log and boards live in the DB)")
    session = PoliteSession.from_config(cfg.sources.get("http"))
    family, brands = cfg.criteria["title_family"], brand_index(cfg)
    known_boards = target_boards(cfg)
    now = utcnow()

    # 1. Budget.
    try:
        account = serpapi.account(session)
    except Exception as exc:
        ctx.errors["xray:account"] = f"{type(exc).__name__}: {exc}"[:300]
        account = None
    n, budget = search_allowance(sc, account, store.xray_searches_since(_london_midnight_utc(now)),
                                 store.xray_searches_since(now - timedelta(days=30)),
                                 clock.london_now(now).date(), ctx.deep)
    log.info("x-ray budget: %s", budget)

    # 2. Search, keep hits on readable ATS boards with role-family titles.
    queries = pick_queries(build_queries(sc), store.xray_last_ran(), n)
    tbs = sc.get("deep_time_filter") if ctx.deep else sc.get("time_filter", "qdr:m")
    hits: dict[tuple[str, str], str] = {}   # (ats, board) -> a sample result title
    links = 0
    for q in queries:
        try:
            results = serpapi.search(session, q, tbs)
        except Exception as exc:
            ctx.errors[f"xray:{q[:80]}"] = f"{type(exc).__name__}: {exc}"[:300]
            store.xray_record_search(q, ctx.deep, 0, 0)  # a failed call may still be billed
            continue
        ats_hits = 0
        for r in results:
            parsed = parse_ats_url(r.get("link") or "")
            if not parsed:
                continue
            ats_hits += 1
            title = r.get("title") or ""
            if _canon(*parsed) in known_boards or not title_in_family(title, family):
                continue
            hits.setdefault(parsed, title)
        links += len(results)
        store.xray_record_search(q, ctx.deep, len(results), ats_hits)

    for ats, board in hits:
        if not store.xray_board(ats, board):
            store.xray_hit_board(ats, board, board_employer(session, ats, board), now)
        else:
            store.xray_hit_board(ats, board, "", now)  # employer kept; only last_hit_at moves

    # 3. Read every board hit within the window (today's and earlier runs').
    since = now - timedelta(days=int(sc.get("reread_board_days", 45)))
    boards = [b for b in store.xray_boards_hit_since(since)
              if _canon(b["ats"], b["board"]) not in known_boards and b["ats"] in FETCHERS]
    boards = boards[: int(sc.get("max_boards_per_run", 80))]
    yielded = 0
    for b in boards:
        pseudo = {"name": b["employer"], "ats": b["ats"], "sector": "unknown",
                  ("url" if b["board"].startswith("http") else "slug"): b["board"]}
        bad: list[str] = []
        try:
            source, jobs, total = fetch_brand(session, pseudo, family, bad)
        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}"[:300]
            ctx.errors[f"xray_board:{b['ats']}/{b['board']}"] = msg
            store.xray_read_board(b["ats"], b["board"], None, msg)
            continue
        store.xray_read_board(b["ats"], b["board"], len(jobs), None)
        if not getattr(FETCHERS[b["ats"]][0], "PARTIAL", False):
            ctx.boards_ok.append((source, b["employer"]))
        for job in jobs:
            job.is_target_brand = False
            job.raw_json = {**(job.raw_json or {}), "found_via": "search_xray"}
            yielded += 1
            yield finish(job, cfg, brands)

    ctx.stats.update({"xray_searches": len(queries), "xray_results": links,
                      "xray_new_hits": len(hits), "xray_boards_read": len(boards),
                      "xray_jobs": yielded, "xray_searches_left": budget["left"] - len(queries)})
