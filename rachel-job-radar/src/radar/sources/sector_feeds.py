"""Sector job boards (spec 5.1 step 5).

Only boards whose robots.txt allows us and that answer a plain, honest client are read.
Each feed lists cheaply first (a sitemap or one listing page) and keeps only titles in the
role family; the job page is fetched only for those, and URLs already in the DB are not
fetched again. Results then go through the same location, look-back and agency checks as
the job-board APIs.

Checked and left out (December 2026), so nobody re-adds them by mistake:
- Guardian Jobs: closed (September 2026).
- CharityJob: Cloudflare challenge, and robots.txt disallows /feeds/.
- Welcome to the Jungle: robots.txt disallows search URLs; company pages answer 403.
- Business of Fashion careers, Drapers jobs, Work in Startups: 403 / bot challenge.
- WorkInSport: now workinsports.com, US-focused, no feed.
"""
from __future__ import annotations

import html as htmlmod
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterator, Optional

from radar.config import Config
from radar.models import Job
from radar.sources import SourceContext, register
from radar.sources.common import (annualise, html_to_text, location_flags, parse_dt,
                                  title_in_family, work_pattern)
from radar.sources.http import NotFound, PoliteSession
from radar.sources.jobboards import brand_index, cheap_ok, finish
from radar.store import utcnow

log = logging.getLogger(__name__)

_LD = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
_PERIOD = {"YEAR": "annual", "MONTH": "monthly", "DAY": "daily", "HOUR": "hourly"}


# --- shared parsing -----------------------------------------------------------------
def sitemap_entries(xml: str) -> list[tuple[str, Optional[str]]]:
    """(loc, lastmod) pairs. Regex, not an XML parser: these files are large and simple."""
    out = []
    for block in re.findall(r"<url>(.*?)</url>", xml, re.S):
        loc = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", block)
        mod = re.search(r"<lastmod>\s*([^<\s]+)\s*</lastmod>", block)
        if loc:
            u = htmlmod.unescape(loc.group(1))
            out.append((u if u.startswith("http") else "https://" + u, mod.group(1) if mod else None))
    return out


def slug_title(url: str, strip_at: bool = False) -> str:
    """'…/job/DTV353/growth-membership-manager' -> 'growth membership manager'."""
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    slug = re.sub(r"^\d+-", "", slug)                        # Escape the City id prefix
    if strip_at and "-at-" in slug:
        slug = slug.rsplit("-at-", 1)[0]
    return re.sub(r"-+", " ", slug).strip()


def slug_ok(title: str, family: list[str], exclude: list[str]) -> bool:
    low = title.lower()
    return title_in_family(title, family) and not any(x in low for x in exclude)


def job_posting(page: str) -> Optional[dict[str, Any]]:
    """The schema.org JobPosting embedded in a job page, if any."""
    for blob in _LD.findall(page):
        try:
            d = json.loads(blob)
        except ValueError:
            continue
        for item in d if isinstance(d, list) else d.get("@graph", [d]):
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def _place(jp: dict[str, Any]) -> str:
    locs = jp.get("jobLocation") or []
    locs = locs if isinstance(locs, list) else [locs]
    parts = []
    for loc in locs:
        a = (loc or {}).get("address") or {}
        if isinstance(a, str):
            parts.append(a)
            continue
        country = {"GB": "United Kingdom", "UK": "United Kingdom"}.get(
            a.get("addressCountry"), a.get("addressCountry"))
        s = ", ".join(str(x) for x in (a.get("addressLocality"), a.get("addressRegion"), country) if x)
        if s:
            parts.append(s)
    return " | ".join(dict.fromkeys(parts))


def _pay(jp: dict[str, Any]) -> tuple[Optional[int], Optional[int], Optional[str], str]:
    bs = jp.get("baseSalary") or {}
    val = bs.get("value") if isinstance(bs, dict) else None
    if not isinstance(val, dict):
        return None, None, None, "GBP"
    period = _PERIOD.get(str(val.get("unitText", "YEAR")).upper(), "annual")
    lo = annualise(val.get("minValue") or val.get("value"), period)
    hi = annualise(val.get("maxValue"), period)
    if not (lo or hi):
        return None, None, None, bs.get("currency") or "GBP"
    return lo, hi, period, bs.get("currency") or "GBP"


def posting_to_job(jp: dict[str, Any], url: str, source: str, employer: str = "",
                   location: str = "", apply_url: Optional[str] = None) -> Job:
    loc = location or _place(jp)
    desc = html_to_text(jp.get("description"))
    _, is_london, uk_remote = location_flags(loc)
    remote = str(jp.get("jobLocationType", "")).upper() == "TELECOMMUTE"
    pattern = "remote" if remote else work_pattern(loc, desc[:2000])
    if pattern == "remote" and location_flags(loc)[0]:
        uk_remote = True
    lo, hi, period, cur = _pay(jp)
    gbp = cur == "GBP"
    valid = parse_dt(jp.get("validThrough"))
    org = (jp.get("hiringOrganization") or {}).get("name") if isinstance(jp.get("hiringOrganization"), dict) else None
    etype = str(jp.get("employmentType") or "").lower()
    ctype = "contract" if any(k in etype for k in ("contract", "temporary", "fixed")) else None
    return Job(
        source=source, source_job_id=url, url=url, apply_url=apply_url or url,
        employer=(employer or org or "Unknown").strip(), title=htmlmod.unescape(jp["title"]).strip(),
        description_text=desc, location_raw=loc, is_london=is_london, is_uk_remote=uk_remote,
        work_pattern=pattern, salary_min=lo if gbp else None, salary_max=hi if gbp else None,
        salary_currency=cur, salary_period=period if gbp else None, salary_stated=bool(gbp and (lo or hi)),
        contract_type=ctype, status="live", posted_at=parse_dt(jp.get("datePosted")),
        closing_date=valid.date() if valid else None,
        raw_json={k: v for k, v in jp.items() if k != "description"},
    )


# --- feeds ---------------------------------------------------------------------------
# Each feed: list(session, sc, since) -> [(url, title)], then page(session, url) -> Job | None.

def _etc_list(session: PoliteSession, sc: dict, since: datetime) -> list[tuple[str, str]]:
    xml = session.request("GET", "https://www.escapethecity.org/sitemap.xml").text
    out = []
    for url, mod in sitemap_entries(xml):
        if "/opportunity/" not in url:
            continue
        if mod and (parse_dt(mod) or since) < since:
            continue
        out.append((url, slug_title(url, strip_at=True)))
    return out


def etc_page(page: str, url: str) -> Optional[Job]:
    """Escape the City: the JobPosting block is thin (no place, odd dates), so read the
    payload its apply button carries, plus the full description block."""
    m = re.search(r'<block-jobs-apply-btn[^>]*payload="([^"]*)"', page)
    if not m:
        return None
    data = json.loads(htmlmod.unescape(m.group(1)))
    hero = data.get("section-hero") or {}
    rows = {i.get("row-label"): i for i in (data.get("section-overview") or {}).get("items", [])}
    loc = (rows.get("Location") or {}).get("short-text") or ""
    pay = (rows.get("Salary") or {}).get("short-text") or ""
    exp = rows.get("Expires") or {}
    no_expiry = "doesn't have a set expiry" in (exp.get("longer-text") or "")
    d = re.search(r'<div class="long">(.*?)</div>\s*</div>', page, re.S)
    jp = {"title": hero.get("job-title") or "", "description": d.group(1) if d else "",
          "datePosted": hero.get("date-posted"),
          "validThrough": None if no_expiry else hero.get("date-expire")}
    if not jp["title"]:
        return None
    job = posting_to_job(jp, url, "escape_the_city", employer=hero.get("org-name") or "",
                         location=loc, apply_url=(hero.get("apply-url") or "").split("?utm_")[0] or None)
    if re.search(r"[1-9]", pay) and "no salary" not in pay.lower():
        job.salary_text = pay             # parsed into numbers in phase 7
    return job


def _jac_list(session: PoliteSession, sc: dict, since: datetime) -> list[tuple[str, str]]:
    idx = session.request("GET", "https://www.jobs.ac.uk/sitemapindex.xml").text
    maps = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", idx)
    out = []
    for sm in maps:
        for url, _ in sitemap_entries(session.request("GET", sm).text):
            if "/job/" in url:
                out.append((url, slug_title(url)))
    return out


def jac_page(page: str, url: str) -> Optional[Job]:
    jp = job_posting(page)
    if not jp:
        return None
    job = posting_to_job(jp, url, "jobs_ac_uk")
    org = jp.get("hiringOrganization") or {}
    if job.employer == "Unknown" and isinstance(org, dict):
        job.employer = org.get("name") or "Unknown"
    return job


GSJ = "https://www.globalsportsjobs.com"


def gsj_listing(page: str) -> list[tuple[str, str]]:
    """Titles sit in the job-card link styled `text-ink`; the same href appears on the
    logo and button, so keep the one with text."""
    out: dict[str, str] = {}
    for href, inner in re.findall(r'href="(/jobs/[0-9a-f-]{36})"[^>]*>(.*?)</a>', page, re.S):
        title = htmlmod.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inner))).strip()
        if title and href not in out:
            out[href] = title
    return [(GSJ + h, t) for h, t in out.items()]


def _gsj_list(session: PoliteSession, sc: dict, since: datetime) -> list[tuple[str, str]]:
    return gsj_listing(session.request("GET", GSJ + "/jobs").text)


def gsj_page(page: str, url: str) -> Optional[Job]:
    jp = job_posting(page)
    return posting_to_job(jp, url, "global_sports_jobs") if jp else None


FEEDS: dict[str, tuple[Callable, Callable[[str, str], Optional[Job]], str]] = {
    # name: (list, parse page, sector to assume when the employer isn't a known brand)
    "escape_the_city": (_etc_list, etc_page, "unknown"),
    "jobs_ac_uk": (_jac_list, jac_page, "education"),
    "global_sports_jobs": (_gsj_list, gsj_page, "fitness_sport"),
}


@register("sector_feeds")
def sector_feeds_source(cfg: Config, ctx: SourceContext) -> Iterator[Job]:
    sc = cfg.sources.get("sector_feeds") or {}
    session = PoliteSession.from_config(cfg.sources.get("http"))
    family, brands = cfg.criteria["title_family"], brand_index(cfg)
    since = utcnow() - timedelta(days=ctx.lookback_days)
    max_pages = sc.get("max_pages_per_feed", 150)
    for name in sc.get("feeds") or []:
        if name not in FEEDS:
            log.warning("sector feed %s has no reader; skipped", name)
            continue
        lister, parse, sector = FEEDS[name]
        fsc = (sc.get("options") or {}).get(name) or {}
        exclude = [x.lower() for x in fsc.get("slug_exclude", [])]
        try:
            listed = lister(session, fsc, since)
        except Exception as exc:
            ctx.errors[f"sector:{name}"] = f"{type(exc).__name__}: {exc}"[:300]
            continue
        wanted = [(u, t) for u, t in listed if slug_ok(t, family, exclude)]
        fresh = [(u, t) for u, t in wanted if not ctx.known_url(u)]
        fetched = 0
        for url, _ in fresh[:max_pages]:
            try:
                job = parse(session.request("GET", url).text, url)
                fetched += 1
            except NotFound:
                continue
            except Exception as exc:
                ctx.errors[f"sector:{name}:{url.rsplit('/', 1)[-1][:60]}"] = f"{type(exc).__name__}: {exc}"[:300]
                continue
            if job is None or not cheap_ok(job, family, since):
                continue
            if job.sector == "unknown":
                job.sector = sector
            yield finish(job, cfg, brands)
        ctx.stats[f"{name}_listed"] = len(listed)
        ctx.stats[f"{name}_matched"] = len(wanted)
        ctx.stats[f"{name}_fetched"] = fetched
        if len(fresh) > max_pages:
            log.info("sector feed %s: %d new pages, fetched first %d", name, len(fresh), max_pages)
