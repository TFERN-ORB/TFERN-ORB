"""ATS detection: which job system does each unconnected brand use?

For each brand without a working reader this
  1. fetches its careers URL (redirects followed by hand, so robots.txt is checked at every hop),
  2. follows iframes and "search jobs"-type links (one level; a homepage gets one extra hop to
     its careers link first),
  3. fingerprints the ATS from URLs, script sources and page markup,
  4. checks a job page for schema.org JobPosting JSON-LD and the careers site's sitemap for
     job URLs,
and returns one Row per brand for the coverage report.

Careers URLs come from the brand's `careers_url` in target_brands.yaml, else from
config/careers_urls.yaml (hand-entered, or found once with SerpApi by `lookup_careers_urls`).

Politeness: every page goes through PoliteSession (1 request/second per host, honest
User-Agent) and is checked against that host's robots.txt first.
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Optional
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests

from devops_radar.sources.http import NotFound, PoliteSession

log = logging.getLogger(__name__)

HTML_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
ROBOTS_AGENT = "DevOpsJobRadar"

# ats key -> reader in brands.FETCHERS (the 11 supported systems; *_eu share a reader)
SUPPORTED = {"greenhouse", "lever", "ashby", "smartrecruiters", "workday", "workable",
             "teamtailor", "personio", "recruitee", "successfactors", "oracle"}


# --------------------------------------------------------------------------- fingerprints
@dataclass(frozen=True)
class Fingerprint:
    ats: str
    domain: str                    # regex for the ATS's own hosts / paths (in URLs)
    markup: tuple[str, ...] = ()   # regexes for tell-tale markup (class names, globals, meta)
    name: str = ""                 # display name, also matched in "powered by <name>"


FINGERPRINTS: list[Fingerprint] = [
    Fingerprint("greenhouse", r"(?:job-)?boards(?:-api)?(?:\.eu)?\.greenhouse\.io|grnh\.se",
                (r"greenhouse\.io/embed/job_board", r"Grnhse\.Settings", r"Greenhouse_?(?:Jobs?|Board|Api)\b|greenhouse_?jobs?\b"), "Greenhouse"),
    Fingerprint("lever", r"(?:jobs|api)(?:\.eu)?\.lever\.co", (r"Lever_?(?:Postings|Jobs)\b|lever_?postings",), "Lever"),
    Fingerprint("ashby", r"(?:jobs|api)\.ashbyhq\.com", (r"ashby_embed", r"__ashbyBaseJobBoardUrl", r"Ashby_?(?:Jobs?|Board)\b"), "Ashby"),
    Fingerprint("smartrecruiters", r"(?:careers|jobs|api)\.smartrecruiters\.com", (r"\bsmartrecruiters\b",), "SmartRecruiters"),
    Fingerprint("workday", r"[a-z0-9-]+\.wd\d+\.myworkday(?:jobs|site)\.com|myworkdayjobs\.com",
                (r"workday-cxs", r"/wday/cxs/"), "Workday"),
    Fingerprint("workable", r"apply\.workable\.com|jobs\.workable\.com|workable\.com/api/v\d",
                (r"whr_embed|workable-embed", r"Workable_?(?:Jobs?|Widget)\b"), "Workable"),
    Fingerprint("teamtailor", r"[a-z0-9-]+\.teamtailor\.com|teamtailor-cdn\.com|scripts\.teamtailor-cdn",
                (r'content="Teamtailor"', r"data-teamtailor"), "Teamtailor"),
    Fingerprint("personio", r"[a-z0-9-]+\.jobs\.personio\.(?:de|com)", (r"\bpersonio\b",), "Personio"),
    Fingerprint("recruitee", r"[a-z0-9-]+\.recruitee\.com|recruitee-cdn", (r'content="Recruitee"', r"\brecruitee\b"), "Recruitee"),
    Fingerprint("successfactors",
                r"successfactors\.(?:com|eu)|sapsf\.(?:com|eu)|jobs\.sap\.com|jobs\.hr\.cloud\.sap|rmkcdn\.successfactors",
                (r"j2w\.init", r"jobTitle-link", r"/platform/js/j2w/"), "SuccessFactors"),
    Fingerprint("oracle", r"oraclecloud\.com/hcmUI/CandidateExperience|fa-[a-z0-9]+-saasfaprod\d*\.fa\.ocs\.oraclecloud\.com",
                (r"CandidateExperience/[a-z]{2}/sites/",), "Oracle Recruiting Cloud"),
    Fingerprint("taleo", r"[a-z0-9-]+\.taleo\.net", (r"taleo\.net/careersection",), "Taleo"),
    Fingerprint("eightfold", r"[a-z0-9-]+\.eightfold\.ai|static\.vscdn\.net",
                (r"\beightfold\b", r"\bpcsx-"), "Eightfold"),
    Fingerprint("phenom", r"phenompeople\.com|cdn\.phenompeople|phenom\.com/(?:careers|jobs)",
                (r"\bphApp\b", r"data-ph-id", r"phenom-(?:widget|jobs)"), "Phenom"),
    Fingerprint("avature", r"[a-z0-9-]+\.avature\.(?:net|com)", (r"\bavature\b",), "Avature"),
    Fingerprint("icims", r"[a-z0-9-]+\.icims\.com", (r"icims_content_iframe", r"iCIMS_"), "iCIMS"),
    Fingerprint("eploy", r"[a-z0-9-]+\.eploy\.(?:net|co\.uk)", (r"\beploy\b",), "Eploy"),
    Fingerprint("pinpoint", r"[a-z0-9-]+\.pinpointhq\.com", (), "Pinpoint"),
    Fingerprint("teamdash", r"teamdash\.com", (), "Teamdash"),
    Fingerprint("hirebridge", r"hirebridge\.com", (), "Hirebridge"),
    Fingerprint("zoho_recruit", r"zohorecruit\.(?:com|eu|in)|recruit\.zoho\.(?:com|eu)", (), "Zoho Recruit"),
    Fingerprint("deel", r"jobs\.deel\.com|deel\.com/careers/", (), "Deel"),
    Fingerprint("inploi", r"inploi\.(?:com|me)", (), "inploi"),
    Fingerprint("bamboohr", r"[a-z0-9-]+\.bamboohr\.com/(?:careers|jobs)", (), "BambooHR"),
    Fingerprint("jobvite", r"jobs\.jobvite\.com|[a-z0-9-]+\.jobvite\.com", (), "Jobvite"),
    Fingerprint("tribepad", r"tribepad\.com", (r"\btribepad\b",), "Tribepad"),
    Fingerprint("rippling", r"ats\.rippling\.com", (), "Rippling"),
    Fingerprint("breezy", r"[a-z0-9-]+\.breezy\.hr", (), "Breezy HR"),
    Fingerprint("jazzhr", r"[a-z0-9-]+\.applytojob\.com", (), "JazzHR"),
    Fingerprint("join", r"join\.com/companies/", (), "JOIN"),
    Fingerprint("dayforce", r"dayforcehcm\.com", (), "Dayforce"),
    Fingerprint("jobtrain", r"jobtrain\.co\.uk", (), "Jobtrain"),
    Fingerprint("hibob", r"[a-z0-9-]+\.careers\.hibob\.com", (), "HiBob"),
    Fingerprint("harri", r"harri\.com/[a-z0-9-]+", (), "Harri"),
    Fingerprint("applied", r"beapplied\.com|app\.beapplied", (r"Hiring with Applied",), "Applied"),
    Fingerprint("manatal", r"careers-page\.com/[a-z0-9-]+", (), "Manatal"),
    Fingerprint("livehire", r"livehire\.com/careers/", (), "LiveHire"),
    Fingerprint("charliehr", r"jobs\.recruit\.charliehr\.com", (), "CharlieHR"),
    Fingerprint("welcome_to_the_jungle", r"welcometothejungle\.com/[a-z-]+/companies/", (), "Welcome to the Jungle"),
]
_FP = {f.ats: f for f in FINGERPRINTS}
_DOMAIN_RES = [(f.ats, re.compile(f.domain, re.I)) for f in FINGERPRINTS]
_MARKUP_RES = [(f.ats, re.compile(m, re.I)) for f in FINGERPRINTS for m in f.markup]
_POWERED_RE = re.compile(r"powered\s+by\s*(?:<[^>]+>\s*)*([A-Za-z][A-Za-z0-9 .-]{2,30})", re.I)

HIGH, MEDIUM, LOW = 3, 2, 1
CONF_NAME = {HIGH: "high", MEDIUM: "medium", LOW: "low", 0: "-"}


# ------------------------------------------------------------------------------ parsing
class _Collector(HTMLParser):
    """Collects links (href + text), iframes, script srcs, form actions, meta refresh and
    JSON-LD blocks from one HTML page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.iframes: list[str] = []
        self.scripts: list[str] = []
        self.forms: list[str] = []
        self.refresh: Optional[str] = None
        self.ld_json: list[str] = []
        self._a: Optional[list] = None
        self._ld: Optional[list] = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "a" and a.get("href"):
            self._a = [a["href"], [a.get("aria-label", ""), a.get("title", "")]]
        elif tag == "iframe" and (a.get("src") or a.get("data-src")):
            self.iframes.append(a.get("src") or a["data-src"])
        elif tag == "script":
            if a.get("src"):
                self.scripts.append(a["src"])
            if a.get("type", "").lower() == "application/ld+json":
                self._ld = []
        elif tag == "form" and a.get("action"):
            self.forms.append(a["action"])
        elif tag == "meta" and a.get("http-equiv", "").lower() == "refresh":
            m = re.search(r"url\s*=\s*['\"]?([^'\";]+)", a.get("content", ""), re.I)
            if m:
                self.refresh = m.group(1).strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._a is not None:
            href, text = self._a
            self.links.append((href, " ".join(t for t in text if t).strip()))
            self._a = None
        elif tag == "script" and self._ld is not None:
            self.ld_json.append("".join(self._ld))
            self._ld = None

    def handle_data(self, data: str) -> None:
        if self._a is not None:
            self._a[1].append(data.strip())
        if self._ld is not None:
            self._ld.append(data)


@dataclass
class Page:
    url: str                       # final URL after redirects
    html: str
    links: list[tuple[str, str]] = field(default_factory=list)   # absolute href, text
    iframes: list[str] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    ld_json: list[str] = field(default_factory=list)
    redirects: list[str] = field(default_factory=list)

    @classmethod
    def parse(cls, url: str, html: str, redirects: list[str] | None = None) -> "Page":
        c = _Collector()
        try:
            c.feed(html)
        except Exception:  # malformed markup: keep whatever was collected
            pass
        absu = lambda u: urljoin(url, u.strip())  # noqa: E731
        links = [(absu(h), t) for h, t in c.links if not h.startswith(("mailto:", "tel:", "javascript:", "#"))]
        links += [(absu(f), "") for f in c.forms]
        if c.refresh:
            links.append((absu(c.refresh), "meta refresh"))
        return cls(url, html, links, [absu(s) for s in c.iframes], [absu(s) for s in c.scripts],
                   c.ld_json, list(redirects or []))


# ------------------------------------------------------------------------- fingerprinting
@dataclass
class Detection:
    ats: str = "unknown"
    confidence: int = 0
    evidence: str = ""
    others: dict[str, int] = field(default_factory=dict)   # other systems seen, best strength

    @property
    def confidence_name(self) -> str:
        return CONF_NAME[self.confidence]


def fingerprint(pages: list[Page]) -> Detection:
    """Score every known system across the pages. Strength:
      high   - the system's domain is in a page URL, a redirect, an iframe or a link
      medium - its domain is only in a script source, or its markup markers are present
      low    - only a "powered by <name>" mention
    The strongest wins; ties go to the system with more separate signals."""
    best: dict[str, int] = {}
    hits: Counter[str] = Counter()
    why: dict[str, str] = {}

    def note(ats: str, strength: int, what: str) -> None:
        hits[ats] += 1
        if strength > best.get(ats, 0):
            best[ats], why[ats] = strength, what

    for p in pages:
        for kind, urls, strength in (
            ("page URL", [p.url] + p.redirects, HIGH),
            ("iframe", p.iframes, HIGH),
            ("link", [u for u, _ in p.links], HIGH),
            ("script", p.scripts, MEDIUM),
        ):
            for u in urls:
                for ats, rx in _DOMAIN_RES:
                    if rx.search(u):
                        # A bare link to the vendor's own site is a "powered by" credit, not a board.
                        s_ = MEDIUM if kind == "link" and _vendor_home(u) else strength
                        note(ats, s_, f"{kind}: {_short(u)}")
        for ats, rx in _MARKUP_RES:
            m = rx.search(p.html)
            if m:
                note(ats, MEDIUM, f"markup: {m.group(0)[:40]}")
        for ats, rx in _DOMAIN_RES:   # ATS URL inside inline JS / JSON config
            if ats not in best and (m := rx.search(p.html)):
                note(ats, MEDIUM, f"markup: {m.group(0)[:40]}")
        for m in _POWERED_RE.finditer(p.html):
            said = m.group(1).lower()
            for f in FINGERPRINTS:
                if f.name and said.startswith(f.name.lower()):
                    note(f.ats, LOW, f"text: powered by {f.name}")

    if not best:
        return Detection()
    order = sorted(best, key=lambda a: (best[a], hits[a]), reverse=True)
    top = order[0]
    return Detection(top, best[top], why[top], {a: best[a] for a in order[1:]})


def _vendor_home(u: str) -> bool:
    p = urlparse(u)
    host = (p.hostname or "").lower()
    return (p.path or "/") in ("", "/") and (host.startswith("www.") or host.count(".") == 1)


def _short(u: str, n: int = 70) -> str:
    u = u.split("?", 1)[0]
    return u if len(u) <= n else u[: n - 1] + "…"


# ----------------------------------------------------------------------- link choosing
_SKIP_IFRAME = re.compile(r"ns\.html|youtube|vimeo|google\.com/maps|recaptcha|doubleclick|googletagmanager|"
                          r"facebook|twitter|instagram|spotify|hotjar|vidyard|wistia|cookie", re.I)
_SEARCH_JOBS = re.compile(
    r"search\s+(?:all\s+)?(?:jobs|roles|vacancies|opportunities)|(?:view|see|browse|explore)\s+(?:all\s+|our\s+)?"
    r"(?:jobs|roles|vacancies|openings|opportunities|positions)|current\s+(?:vacancies|openings|opportunities|roles)|"
    r"open\s+(?:roles|positions|vacancies)|all\s+(?:jobs|roles|vacancies)|job\s+search|find\s+(?:a\s+|your\s+)?(?:job|role)|"
    r"(?:latest|our)\s+(?:jobs|vacancies|roles)|^(?:jobs|vacancies|open roles|opportunities)$", re.I)
_SEARCH_HREF = re.compile(r"/(?:search-?jobs|job-?search|jobs/search|vacancies|current-?vacancies|open-?roles|"
                          r"all-?jobs|jobs/?$|en/sites/)", re.I)
_CAREERS = re.compile(r"\bcareers?\b|\bjobs\b|work\s+(?:with|for|at)\s+us|join\s+(?:us|our\s+team|the\s+team)|"
                      r"\bvacancies\b|\bwe'?re\s+hiring\b", re.I)
_CAREERS_HREF = re.compile(r"/(?:careers?|jobs|join-?us|work-?with-?us|work-?for-?us|vacancies)(?:[/?#.]|$)|"
                           r"^https?://(?:careers|jobs)\.", re.I)


def _is_ats(u: str) -> bool:
    return any(rx.search(u) for _, rx in _DOMAIN_RES)


def _same_site(a: str, b: str) -> bool:
    ha, hb = urlparse(a).hostname or "", urlparse(b).hostname or ""
    root = lambda h: ".".join(h.split(".")[-3:]) if re.search(r"\.(?:co|org|ac|gov)\.uk$", h) \
        else ".".join(h.split(".")[-2:])  # noqa: E731
    return root(ha) == root(hb)


def next_pages(page: Page, seen: set[str], careers_hop: bool) -> list[str]:
    """Pages worth one more fetch, best first: iframes, links into a known ATS, "search jobs"
    links; with careers_hop (a homepage), "Careers"/"Work with us" links too."""
    out: list[str] = []

    bare = lambda x: x.split("?", 1)[0].split("#", 1)[0].rstrip("/")  # noqa: E731
    have = {bare(x) for x in seen} | {bare(page.url)}

    def add(u: str) -> None:
        u = u.split("#", 1)[0]
        if SKIP_RESULT_HOSTS.search(urlparse(u).hostname or ""):   # never job boards / social sites
            return
        if u.startswith("http") and bare(u) not in have:   # one fetch per path (no ?lng= variants)
            have.add(bare(u))
            out.append(u)

    for u in page.iframes:
        if not _SKIP_IFRAME.search(u):
            add(u)
    ats_links = [u for u, _ in page.links if _is_ats(u)]
    for u in sorted(ats_links, key=lambda x: (job_link_score(x) > 0, len(x)))[:2]:  # boards before job pages
        add(u)
    for u, t in page.links:
        if _SEARCH_JOBS.search(t) or (_SEARCH_HREF.search(urlparse(u).path or "") and _same_site(u, page.url)):
            add(u)
    if careers_hop:
        for u, t in page.links:
            # Off-site only when the URL itself says careers (e.g. a parent company's page).
            if (_CAREERS_HREF.search(u) or re.search(r"careers?|jobs", urlparse(u).path or "", re.I)
                    or _is_ats(u)) or (_CAREERS.search(t) and _same_site(u, page.url)):
                add(u)
    return out


# ----------------------------------------------------------------------- job pages, JSON-LD
_JOB_PATTERNS = [re.compile(p, re.I) for p in (
    r"greenhouse\.io/[^/]+/jobs/\d+", r"[?&]gh_jid=\d+", r"lever\.co/[^/]+/[0-9a-f-]{36}",
    r"ashbyhq\.com/[^/]+/[0-9a-f-]{36}", r"myworkdayjobs\.com/.+/job/", r"smartrecruiters\.com/[^/]+/\d{6,}",
    r"workable\.com/(?:[^/]+/)?j/[0-9A-F]{6,}", r"/jobs/\d{4,}", r"jobs\.personio\.[a-z]+/job/\d+",
    r"recruitee\.com/o/", r"/job/[^/]+/\d{6,}", r"CandidateExperience/.+/job/\d+",
    r"taleo\.net/.+jobdetail", r"icims\.com/jobs/\d+", r"avature\.net/.+/JobDetail", r"/careers/job/\d+",
    r"[?&](?:pid|jobId|job_id|jobid|vacancyId|id)=\d{3,}", r"/(?:job|jobs|vacancy|vacancies|role|roles|position|"
    r"positions|opportunit(?:y|ies)|careers?)/[a-z0-9]+(?:-[a-z0-9]+){2,}/?$",
)]
_NOT_JOB = re.compile(r"/(?:search|category|categories|location|locations|department|teams?|benefits|"
                      r"life-at|our-|about|faq|privacy|cookie|blog|news|events|students?|graduates?|apprentice)", re.I)


def job_link_score(u: str) -> int:
    if _NOT_JOB.search(urlparse(u).path or ""):
        return 0
    return sum(1 for rx in _JOB_PATTERNS if rx.search(u))


def job_links(pages: list[Page], limit: int = 2) -> list[str]:
    found: list[str] = []
    for p in pages:
        for u, _ in p.links:
            u = u.split("#", 1)[0]
            if u.startswith("http") and job_link_score(u) and u not in found:
                found.append(u)
    return found[:limit]


def _walk_types(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, dict):
        t = obj.get("@type")
        out += t if isinstance(t, list) else [t] if isinstance(t, str) else []
        for v in obj.values():
            out += _walk_types(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _walk_types(v)
    return out


def has_job_posting(page: Page) -> bool:
    for block in page.ld_json:
        try:
            data = json.loads(block.strip().rstrip(";"))
        except ValueError:
            # Some sites put several objects or stray characters in one block; fall back to text.
            if re.search(r'"@type"\s*:\s*\[?\s*"JobPosting"', block):
                return True
            continue
        if "JobPosting" in _walk_types(data):
            return True
    return False


# ---------------------------------------------------------------------------- sitemaps
_LOC = re.compile(r"<loc>\s*(.*?)\s*</loc>", re.I | re.S)


def parse_sitemap(body: bytes) -> tuple[bool, list[str]]:
    """(is_index, locs). Handles gzipped sitemaps."""
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    text = body.decode("utf-8", "replace")
    return bool(re.search(r"<sitemapindex", text, re.I)), [l.replace("&amp;", "&") for l in _LOC.findall(text)]


def _sitemap_priority(u: str) -> int:
    return 0 if re.search(r"job|career|vacanc|position|role", urlparse(u).path, re.I) else 1


# -------------------------------------------------------------------------------- fetch
class Fetcher:
    """Polite HTML/XML fetches: robots.txt checked for every host before any other request,
    redirects followed by hand (robots-checked at every hop), 1 req/s per host via
    PoliteSession."""

    def __init__(self, session: PoliteSession, max_redirects: int = 6):
        self.s = session
        self.max_redirects = max_redirects
        self._robots: dict[str, tuple[Optional[robotparser.RobotFileParser], list[str], str]] = {}

    def robots(self, url: str) -> tuple[Optional[robotparser.RobotFileParser], list[str], str]:
        """(parser or None, sitemap URLs, note). Per RFC 9309: a 4xx robots.txt means
        everything is allowed; a 5xx or no answer means nothing is."""
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base in self._robots:
            return self._robots[base]
        rp = robotparser.RobotFileParser()
        note = ""
        try:
            r = self.s.request("GET", base + "/robots.txt", headers={"Accept": "text/plain,*/*"},
                               allow_redirects=True)
            rp.parse(r.text.splitlines())
            sitemaps = rp.site_maps() or []
        except NotFound:
            rp.parse([])
            sitemaps = []
        except requests.HTTPError as e:
            code = int(str(e).split()[0]) if str(e)[:3].isdigit() else 500
            if code < 500:
                rp.parse([])
            else:
                rp, note = None, f"robots.txt unreachable ({code}); treated as disallowed"
            sitemaps = []
        except Exception as e:
            rp, sitemaps, note = None, [], f"robots.txt unreachable ({str(e)[:50]}); treated as disallowed"
        self._robots[base] = (rp, list(sitemaps), note)
        return self._robots[base]

    def allowed(self, url: str) -> tuple[bool, str]:
        rp, _, note = self.robots(url)
        if rp is None:
            return False, note
        if not rp.can_fetch(ROBOTS_AGENT, url):
            return False, f"blocked by robots.txt: {_short(url, 60)}"
        return True, ""

    def get(self, url: str, accept: str = HTML_ACCEPT) -> tuple[Optional[requests.Response], list[str], str]:
        """(response or None, redirect chain, note)."""
        chain: list[str] = []
        for _ in range(self.max_redirects + 1):
            ok, why = self.allowed(url)
            if not ok:
                return None, chain, why
            try:
                r = self.s.request("GET", url, headers={"Accept": accept}, allow_redirects=False)
            except NotFound as e:
                return None, chain, f"{e}"
            except Exception as e:
                return None, chain, f"{type(e).__name__}: {str(e)[:80]}"
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                chain.append(url)
                url = urljoin(url, r.headers["Location"])
                continue
            return r, chain, ""
        return None, chain, "too many redirects"

    def page(self, url: str) -> tuple[Optional[Page], str]:
        r, chain, note = self.get(url)
        if r is None:
            return None, note
        ctype = r.headers.get("Content-Type", "")
        if ctype and "html" not in ctype and "xml" not in ctype:
            return None, f"not HTML ({ctype.split(';')[0]}): {_short(url, 50)}"
        final = r.url if isinstance(getattr(r, "url", None), str) and r.url else url
        return Page.parse(final, r.text, chain), ""


# ------------------------------------------------------------------------------ results
@dataclass
class Row:
    brand: str
    sector: str
    careers_url: str
    url_source: str          # config | manual | search | none
    detected_ats: str = "unknown"
    confidence: str = "-"
    reader: str = "no"       # yes when we already have a reader for the detected system
    json_ld: str = "-"       # yes | no | no job page found | not checked
    sitemap: str = "-"       # yes (N job URLs) | no job URLs | no sitemap | not checked
    final_url: str = ""
    evidence: str = ""
    notes: str = ""
    configured_ats: str = "unknown"

    @property
    def matches_config(self) -> Optional[bool]:
        if self.configured_ats in ("unknown", "custom", ""):
            return None
        return self.configured_ats.replace("_eu", "") == self.detected_ats


def detect_brand(fetch: Fetcher, brand: dict[str, Any], careers_url: Optional[str], url_source: str,
                 max_pages: int = 6) -> Row:
    row = Row(brand["name"], brand.get("sector", ""), careers_url or "", url_source,
              configured_ats=brand.get("ats", "unknown"))
    notes: list[str] = []
    if not careers_url:
        row.notes = "no careers URL"
        row.json_ld = row.sitemap = "not checked"
        return row

    first, why = fetch.page(careers_url)
    if first is None:
        row.notes = why
        row.json_ld = row.sitemap = "not checked"
        # The URL alone can still name the system (e.g. a Workday board that answered 429).
        det = fingerprint([Page(careers_url, "")])
        if det.ats != "unknown":
            row.detected_ats, row.confidence, row.evidence = det.ats, det.confidence_name, det.evidence
            row.reader = "yes" if det.ats in SUPPORTED else "no"
            row.notes += "; page not fetched, system read from the URL"
        return row
    row.final_url = first.url
    pages = [first]
    seen = {careers_url, first.url, *first.redirects}
    home = urlparse(careers_url).path.strip("/") == "" and not _CAREERS_HREF.search(careers_url)
    queue = next_pages(first, seen, careers_hop=home)
    fetched = 1
    hopped_careers = False
    while queue and fetched < max_pages:
        u = queue.pop(0)
        seen.add(u)
        p, why = fetch.page(u)
        fetched += 1
        if p is None:
            if why.startswith(("blocked", "robots")):
                notes.append(why)
            continue
        pages.append(p)
        seen.update([p.url, *p.redirects])
        # An iframe is part of the page it sits in, so open it even one level down.
        queue = [u for u in p.iframes if u.startswith("http") and not _SKIP_IFRAME.search(u)
                 and u not in seen and u not in queue] + queue
        # A homepage gets one extra hop: from its careers page, follow search-jobs links too.
        if home and not hopped_careers and (_CAREERS_HREF.search(u) or _CAREERS_HREF.search(p.url)):
            hopped_careers = True
            queue = next_pages(p, seen, careers_hop=False) + queue

    det = fingerprint(pages)
    row.detected_ats, row.confidence, row.evidence = det.ats, det.confidence_name, det.evidence
    if det.ats == "unknown":
        own = [u for u in job_links(pages, limit=50) if _same_site(u, pages[-1].url) or _same_site(u, first.url)]
        if own:
            notes.append(f"own job site, no ATS seen ({len(own)} job links)")
        elif home and not hopped_careers:
            notes.append("no careers link found on the homepage")
        else:
            notes.append("no ATS seen (page may build its job list in JavaScript)")
    row.reader = "yes" if det.ats in SUPPORTED else "no"
    if det.others:
        notes.append("also: " + ", ".join(f"{a} ({CONF_NAME[s]})" for a, s in list(det.others.items())[:3]))

    # JSON-LD: any fetched page that already is a job page, else up to 2 job links.
    if any(has_job_posting(p) for p in pages):
        row.json_ld = "yes"
    else:
        links = [u for u in job_links(pages) if u not in seen]
        if not links:
            row.json_ld = "no job page found"
        else:
            checked = 0
            row.json_ld = "no"
            for u in links:
                p, why = fetch.page(u)
                if p is None:
                    if why:
                        notes.append(f"job page: {why}")
                    continue
                checked += 1
                if has_job_posting(p):
                    row.json_ld = "yes"
                    break
            if not checked:
                row.json_ld = "not checked"

    row.sitemap = check_sitemap(fetch, row.final_url or careers_url, notes)
    if (rp_note := fetch.robots(row.final_url or careers_url)[2]):
        notes.append(rp_note)
    row.notes = "; ".join(dict.fromkeys(n for n in notes if n))
    return row


def check_sitemap(fetch: Fetcher, url: str, notes: list[str], max_children: int = 3) -> str:
    _, listed, _ = fetch.robots(url)
    p = urlparse(url)
    candidates = list(listed) or [f"{p.scheme}://{p.netloc}/sitemap.xml"]
    candidates.sort(key=_sitemap_priority)
    found_any = False
    job_urls: set[str] = set()
    for sm in candidates[:3]:
        r, _, why = fetch.get(sm, accept="application/xml,text/xml,*/*")
        if r is None:
            if why.startswith("blocked"):
                notes.append(f"sitemap {why}")
            continue
        try:
            is_index, locs = parse_sitemap(r.content)
        except Exception:
            continue
        if not locs:
            continue
        found_any = True
        if is_index:
            children = sorted(locs, key=_sitemap_priority)
            children = [c for c in children if _sitemap_priority(c) == 0][:max_children] or children[:1]
            for child in children:
                cr, _, _ = fetch.get(child, accept="application/xml,text/xml,*/*")
                if cr is None:
                    continue
                try:
                    _, clocs = parse_sitemap(cr.content)
                except Exception:
                    continue
                job_urls.update(u for u in clocs if job_link_score(u))
        else:
            job_urls.update(u for u in locs if job_link_score(u))
        if job_urls:
            break
    if job_urls:
        return f"yes ({len(job_urls)} job URLs)"
    return "no job URLs" if found_any else "no sitemap"


# --------------------------------------------------------------------- careers URL lookup
SKIP_RESULT_HOSTS = re.compile(
    r"linkedin\.|indeed\.|glassdoor\.|wikipedia\.|reed\.co\.uk|totaljobs\.|cv-library\.|adzuna\.|monster\.|"
    r"simplyhired\.|ziprecruiter\.|welcometothejungle\.|otta\.|builtin|crunchbase\.|trustpilot\.|facebook\.|"
    r"instagram\.|twitter\.|x\.com|youtube\.|tiktok\.|theorg\.|escapethecity\.|workinstartups\.|"
    r"companieshouse|find-and-update\.company-information|bloomberg\.|ft\.com|thegrocer\.|"
    r"jobs\.ac\.uk|guardianjobs|prospects\.ac\.uk|jooble|careerjet|uk\.jobrapido|talent\.com|"
    r"learn4good|jobijoba|bebee\.|caterer\.com|nonclinicalphysicianjobs|theladders|startup\.jobs|"
    r"jobs\.thestage|productionbase|businessoffashion\.com/careers|joinhandshake|nursefern|"
    r"glassdoor|comparably|levels\.fyi|amazon\.|ebay\.|reddit\.|pinterest\.|tes\.com/jobs", re.I)
SECTOR_HINT = {"fashion": "fashion", "fitness_sport": "fitness", "womens_health": "women's health",
               "education": "education"}


def _name_tokens(name: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", name.lower().replace("&", "and")) if len(w) > 2
            and w not in {"the", "and", "ltd", "group", "brewery", "uk"}]


def _brand_in_host(name: str, u: str) -> bool:
    """The brand's first word (or its initials) starts one of the URL's host labels, or, for
    a shared ATS host, appears in the board path. Stops 'Balance' matching newbalance.com."""
    toks = _name_tokens(name)
    if not toks:
        return False
    p = urlparse(u)
    labels = [l.replace("-", "") for l in (p.hostname or "").lower().split(".")]
    initials = "".join(w[0] for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in {"and", "the"})
    if any(l.startswith(toks[0]) or (len(initials) > 2 and l == initials) for l in labels):
        return True
    return _is_ats(u) and toks[0] in (p.path or "").lower().replace("-", "")


def pick_careers_result(name: str, results: list[dict[str, Any]]) -> tuple[Optional[str], str]:
    """Choose the brand's own careers page (or its ATS board) from Google results. A result
    must carry the brand in its host (or ATS board path) and not be a job board or social site."""
    scored = []
    for rank, r in enumerate(results[:8]):
        u = r.get("link") or ""
        host = (urlparse(u).hostname or "").lower()
        if not u or SKIP_RESULT_HOSTS.search(host) or not _brand_in_host(name, u):
            continue
        hay = (host + urlparse(u).path).lower().replace("-", "")
        score = 0.0
        if _CAREERS_HREF.search(u) or re.search(r"career|jobs|vacanc|join|workwith|workfor|workat|hiring", hay):
            score += 3
        if _is_ats(u):
            score += 3
        if re.search(r"/(?:blog|news|press|article|posts?)/", urlparse(u).path or "", re.I):
            score -= 3
        score -= rank * 0.5
        scored.append((score, -rank, u, r.get("title", "")))
    if not scored:
        return None, "no usable result"
    scored.sort(reverse=True)
    score, _, u, title = scored[0]
    return u, f"search: {title[:60]}" + ("" if score >= 2 else " (weak: no careers wording)")


def lookup_careers_urls(session: PoliteSession, brands: list[dict[str, Any]], hints: dict[str, str],
                        max_searches: int, search: Callable[[PoliteSession, str], list[dict]] | None = None,
                        ) -> dict[str, dict[str, Any]]:
    """One SerpApi search per brand (at most max_searches). Returns name -> entry for
    careers_urls.yaml. Caller checks the budget."""
    from devops_radar.sources import serpapi

    search = search or (lambda s, q: serpapi.search(s, q))
    out: dict[str, dict[str, Any]] = {}
    for b in brands[:max_searches]:
        hint = hints.get(b["name"]) or SECTOR_HINT.get(b.get("sector", ""), "")
        q = " ".join(x for x in (b["name"], hint, "careers") if x)
        try:
            results = search(session, q)
        except Exception as e:
            out[b["name"]] = {"url": None, "source": "search", "note": f"search failed: {type(e).__name__}", "query": q}
            continue
        url, note = pick_careers_result(b["name"], results)
        out[b["name"]] = {"url": url, "source": "search", "note": note, "query": q,
                          "candidates": [r.get("link") for r in results[:3]]}
    return out


# ------------------------------------------------------------------------------- runner
def careers_url_for(brand: dict[str, Any], table: dict[str, Any]) -> tuple[Optional[str], str]:
    if brand.get("careers_url"):
        return brand["careers_url"], "config"
    e = table.get(brand["name"]) or {}
    if e.get("url"):
        return e["url"], e.get("source", "manual")
    return None, "none"


def run_detection(brands: list[dict[str, Any]], table: dict[str, Any], session: PoliteSession,
                  workers: int = 8) -> list[Row]:
    fetch = Fetcher(session)

    done = [0]

    def one(b: dict[str, Any]) -> Row:
        url, src = careers_url_for(b, table)
        try:
            row = detect_brand(fetch, b, url, src)
            done[0] += 1
            log.info("[%d/%d] %s: %s (%s)", done[0], len(brands), b["name"], row.detected_ats, row.confidence)
            return row
        except Exception as e:  # one brand must never sink the run
            log.exception("ats-detect %s", b["name"])
            return Row(b["name"], b.get("sector", ""), url or "", src, notes=f"error: {type(e).__name__}: {e}"[:120],
                       configured_ats=b.get("ats", "unknown"))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, brands))


COLUMNS = ["brand", "careers_url", "detected_ats", "confidence", "json_ld", "sitemap", "notes"]
EXTRA = ["sector", "url_source", "reader", "final_url", "evidence", "configured_ats"]


def write_report(rows: list[Row], out_dir: Path, today: date) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / f"ats-coverage-{today.isoformat()}"
    paths = {"csv": stem.with_suffix(".csv"), "md": stem.with_suffix(".md"), "json": stem.with_suffix(".json")}
    with paths["csv"].open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS + EXTRA, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(asdict(r))
    paths["json"].write_text(json.dumps([asdict(r) for r in rows], indent=1), encoding="utf-8")
    paths["md"].write_text(format_markdown(rows, today), encoding="utf-8")
    return paths


def summary(rows: list[Row]) -> list[tuple[str, int, str, list[str]]]:
    """[(ats, count, reader yes/no, brands)], biggest first, unknown last."""
    by: dict[str, list[str]] = {}
    for r in rows:
        by.setdefault(r.detected_ats, []).append(r.brand)
    order = sorted(by, key=lambda a: (a == "unknown", -len(by[a]), a))
    return [(a, len(by[a]), "yes" if a in SUPPORTED else ("-" if a == "unknown" else "no"), sorted(by[a]))
            for a in order]


def _cell(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ")


def format_markdown(rows: list[Row], today: date) -> str:
    lines = [f"# ATS coverage report – {today.isoformat()}", "",
             f"{len(rows)} brands checked.", "", "## Brands per system", "",
             "| System | Brands | Reader built? | Which |", "|---|---:|---|---|"]
    for ats, n, reader, names in summary(rows):
        lines.append(f"| {ats} | {n} | {reader} | {_cell(', '.join(names))} |")
    checked = [r for r in rows if r.matches_config is not None]
    if checked:
        ok = sum(1 for r in checked if r.matches_config)
        lines += ["", f"Accuracy on brands with a known system: {ok}/{len(checked)} matched."]
    lines += ["", "## Every brand", "",
              "| Brand | Careers URL | Detected ATS | Confidence | JSON-LD | Sitemap | Notes |",
              "|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r.detected_ats == "unknown", r.detected_ats, r.brand)):
        note = "; ".join(x for x in (r.evidence and f"evidence: {r.evidence}", r.notes) if x)
        lines.append(f"| {_cell(r.brand)} | {_cell(r.careers_url)} | {r.detected_ats} | {r.confidence} | "
                     f"{r.json_ld} | {r.sitemap} | {_cell(note)} |")
    return "\n".join(lines) + "\n"


def format_summary(rows: list[Row]) -> str:
    lines = [f"{'System':<24}{'Brands':>7}  Reader"]
    for ats, n, reader, _ in summary(rows):
        lines.append(f"{ats:<24}{n:>7}  {reader}")
    unknown = sorted(r.brand for r in rows if r.detected_ats == "unknown")
    if unknown:
        lines += ["", f"Unknown ({len(unknown)}): " + ", ".join(unknown)]
    return "\n".join(lines)


# ------------------------------------------------------------------- careers_urls.yaml
def load_careers_table(path: Path) -> dict[str, dict[str, Any]]:
    import yaml

    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def save_careers_table(path: Path, table: dict[str, dict[str, Any]]) -> None:
    """Rewrite the file, keeping its leading comment block and one brand per line."""
    import yaml

    header = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("#"):
                break
            header.append(line)
    def flow(x: Any) -> str:
        return yaml.safe_dump(x, default_flow_style=True, allow_unicode=True, width=10_000,
                              sort_keys=False).strip().removesuffix("...").strip()

    body = [f"{flow(k)}: {flow(v)}" for k, v in table.items()]
    path.write_text("\n".join(header + body) + "\n", encoding="utf-8")


def spendable_searches(session: PoliteSession, reserve: int) -> tuple[int, Optional[dict]]:
    """Searches that may be spent now without touching the X-ray reserve (free account call)."""
    from devops_radar.sources import serpapi

    acct = serpapi.account(session)
    left = acct.get("total_searches_left")
    return (max(0, int(left) - reserve) if left is not None else 0), acct
