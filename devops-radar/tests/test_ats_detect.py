"""ats-detect: fingerprints (on saved real pages), link following, robots.txt, JSON-LD,
sitemaps, careers-URL picking and the report. No network: a fake session serves fixtures."""
from __future__ import annotations

import gzip
from datetime import date
from pathlib import Path

import pytest
import requests

from devops_radar import ats_detect as ad
from devops_radar.sources.http import NotFound

FIX = Path(__file__).parent / "fixtures" / "ats_detect"


def fx(name: str) -> str:
    if not (FIX / name).exists():
        pytest.skip(f"fixture {name} not captured yet")
    return (FIX / name).read_text(encoding="utf-8")


class Resp:
    def __init__(self, url, status=200, body="", headers=None):
        self.url, self.status_code = url, status
        self.content = body if isinstance(body, bytes) else body.encode()
        self.text = self.content.decode("utf-8", "replace")
        self.headers = {"Content-Type": "text/html; charset=utf-8", **(headers or {})}


class FakeSession:
    """routes: url -> body | (status, body, headers). Missing URLs answer 404, like the web.
    Mimics PoliteSession: 404/410 -> NotFound, other 4xx/5xx -> HTTPError."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def request(self, method, url, **kw):
        self.calls.append(url)
        r = self.routes.get(url)
        if r is None:
            raise NotFound(f"404 {url}")
        status, body, headers = r if isinstance(r, tuple) else (200, r, {})
        if status in (404, 410):
            raise NotFound(f"{status} {url}")
        if status >= 400:
            raise requests.HTTPError(f"{status} {url}")
        return Resp(url, status, body, headers)


def detect(routes, url, brand="Brand"):
    s = FakeSession(routes)
    row = ad.detect_brand(ad.Fetcher(s), {"name": brand, "sector": "other"}, url, "manual")
    return row, s


# ------------------------------------------------------------- fingerprints on real pages
@pytest.mark.parametrize("fixture,url,ats,conf", [
    ("nike_careers.html", "https://careers.nike.com/", "avature", "high"),
    ("itv_careers.html", "https://careers.itv.com/", "oracle", "high"),
    ("bbc_careers.html", "https://careers.bbc.co.uk/", "successfactors", "medium"),
    ("lululemon_careers.html", "https://careers.lululemon.com/en_US/careers", "avature", "medium"),
    ("dice_jobs.html", "https://dice.fm/jobs", "greenhouse", "medium"),
])
def test_fingerprint_real_pages(fixture, url, ats, conf):
    det = ad.fingerprint([ad.Page.parse(url, fx(fixture))])
    assert (det.ats, det.confidence_name) == (ats, conf)


@pytest.mark.parametrize("fixture,url,ats,conf", [
    ("eightfold_careers.html", "https://apply.careers.microsoft.com/careers", "eightfold", "medium"),
    ("phenom_careers.html", "https://careers.lilly.com/us/en", "phenom", "medium"),
    ("workday_careers.html", "https://abercrombie.wd108.myworkdayjobs.com/anf", "workday", "high"),
])
def test_fingerprint_other_real_pages(fixture, url, ats, conf):
    det = ad.fingerprint([ad.Page.parse(url, fx(fixture))])
    assert (det.ats, det.confidence_name) == (ats, conf)


# iCIMS and Taleo: no live page could be saved (the dev proxy refuses taleo.net; the iCIMS
# tenants tried were gone), so these use their documented URL / embed formats.
@pytest.mark.parametrize("html,ats", [
    ('<iframe id="icims_content_iframe" src="https://careers-acme.icims.com/jobs/intro?in_iframe=1"></iframe>', "icims"),
    ('<a href="https://acme.taleo.net/careersection/2/jobsearch.ftl?lang=en">Search jobs</a>', "taleo"),
    ('<a href="https://hcm.sapsf.eu/career?company=acme">Jobs</a>', "successfactors"),
    ('<a href="https://acme.avature.net/careers">Jobs</a>', "avature"),
    ('<a href="https://jobs.smartrecruiters.com/Acme">Jobs</a>', "smartrecruiters"),
    ('<a href="https://acme.jobs.personio.de/">Jobs</a>', "personio"),
    ('<a href="https://acme.recruitee.com/">Jobs</a>', "recruitee"),
    ('<a href="https://jobs.ashbyhq.com/acme">Jobs</a>', "ashby"),
    ('<a href="https://jobs.eu.lever.co/acme">Jobs</a>', "lever"),
])
def test_fingerprint_url_formats(html, ats):
    det = ad.fingerprint([ad.Page.parse("https://careers.acme.com/", html)])
    assert (det.ats, det.confidence) == (ats, ad.HIGH)


def test_no_false_positive_on_ordinary_shop_page():
    # Real homepage: says "deploy" and "lever" (the word) but uses no ATS.
    det = ad.fingerprint([ad.Page.parse("https://www.allbirds.co.uk/", fx("allbirds_home.html"))])
    assert det.ats == "unknown"


def test_strength_order_and_others():
    html = ('<script src="https://cdn.phenompeople.com/x.js"></script>'
            '<a href="https://acme.wd3.myworkdayjobs.com/External">Jobs</a> Powered by Taleo')
    det = ad.fingerprint([ad.Page.parse("https://careers.acme.com/", html)])
    assert det.ats == "workday" and det.confidence == ad.HIGH
    assert det.others == {"phenom": ad.MEDIUM, "taleo": ad.LOW}


def test_vendor_homepage_link_is_only_medium():
    det = ad.fingerprint([ad.Page.parse("https://arkonline.org/careers/",
                                        '<a href="https://www.eploy.co.uk">Powered by Eploy</a>')])
    assert (det.ats, det.confidence) == ("eploy", ad.MEDIUM)


def test_markup_words_need_whole_word():
    assert ad.fingerprint([ad.Page.parse("https://x.com/", "<p>We deploy daily</p>")]).ats == "unknown"
    assert ad.fingerprint([ad.Page.parse("https://x.com/", "<div class='eploy-widget'>")]).ats == "eploy"


# ------------------------------------------------------------------------ crawling rules
ROBOTS_OK = "User-agent: *\nDisallow: /private/\n"


def test_follows_redirect_iframe_and_search_jobs_link():
    routes = {
        "https://brand.com/robots.txt": ROBOTS_OK,
        "https://brand.com/careers": (301, "", {"Location": "/careers/"}),
        "https://brand.com/careers/": '<a href="/careers/search">Search all jobs</a>'
                                      '<iframe src="https://www.youtube.com/embed/x"></iframe>',
        "https://brand.com/careers/search": '<iframe src="https://brand.teamtailor.com/jobs"></iframe>',
        "https://brand.teamtailor.com/robots.txt": "",
        "https://brand.teamtailor.com/jobs": '<a href="https://brand.teamtailor.com/jobs/123456-account-manager">AM</a>',
        "https://brand.teamtailor.com/jobs/123456-account-manager":
            '<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"AM"}</script>',
    }
    row, s = detect(routes, "https://brand.com/careers")
    assert row.detected_ats == "teamtailor" and row.confidence == "high"
    assert row.json_ld == "yes" and row.reader == "yes"
    assert row.final_url == "https://brand.com/careers/"
    assert not any("youtube" in c for c in s.calls)   # video iframes are not followed


def test_homepage_gets_one_careers_hop_then_search_link():
    routes = {
        "https://shop.co.uk/robots.txt": "",
        "https://shop.co.uk/": '<footer><a href="/pages/careers">Careers</a><a href="/blog/news">News</a></footer>',
        "https://shop.co.uk/pages/careers": '<a href="https://apply.workable.com/shop/">View all vacancies</a>',
        "https://apply.workable.com/robots.txt": "",
        "https://apply.workable.com/shop/": "<html></html>",
    }
    row, s = detect(routes, "https://shop.co.uk/")
    assert row.detected_ats == "workable"
    assert "https://shop.co.uk/blog/news" not in s.calls


def test_robots_disallow_is_respected():
    routes = {
        "https://brand.com/robots.txt": "User-agent: *\nDisallow: /jobs\n",
        "https://brand.com/careers": '<a href="/jobs">See all jobs</a>',
        "https://brand.com/jobs": '<a href="https://jobs.lever.co/brand">x</a>',
    }
    row, s = detect(routes, "https://brand.com/careers")
    assert "https://brand.com/jobs" not in s.calls
    assert "blocked by robots.txt" in row.notes and row.detected_ats == "unknown"


def test_robots_for_our_agent_name():
    routes = {"https://brand.com/robots.txt": "User-agent: DevOpsJobRadar\nDisallow: /\n",
              "https://brand.com/careers": "<p>hi</p>"}
    row, s = detect(routes, "https://brand.com/careers")
    assert s.calls == ["https://brand.com/robots.txt"] and "blocked by robots.txt" in row.notes


def test_robots_5xx_means_stay_out_and_4xx_means_allowed():
    row, s = detect({"https://a.com/robots.txt": (503, "", {}), "https://a.com/careers": "x"}, "https://a.com/careers")
    assert s.calls == ["https://a.com/robots.txt"] and "treated as disallowed" in row.notes
    row, s = detect({"https://b.com/robots.txt": (403, "", {}), "https://b.com/careers": "<p>x</p>"},
                    "https://b.com/careers")
    assert "https://b.com/careers" in s.calls


def test_blocked_page_and_missing_url_are_reported_not_raised():
    row, _ = detect({"https://a.com/robots.txt": "", "https://a.com/careers": (403, "", {})}, "https://a.com/careers")
    assert row.notes.startswith("HTTPError: 403") and row.json_ld == "not checked"
    row = ad.detect_brand(ad.Fetcher(FakeSession({})), {"name": "X"}, None, "none")
    assert row.notes == "no careers URL"


def test_ats_url_identified_even_when_page_refuses():
    routes = {"https://acme.wd1.myworkdayjobs.com/robots.txt": "",
              "https://acme.wd1.myworkdayjobs.com/Careers": (429, "", {})}
    row, _ = detect(routes, "https://acme.wd1.myworkdayjobs.com/Careers")
    assert (row.detected_ats, row.confidence, row.reader) == ("workday", "high", "yes")
    assert "429" in row.notes and "read from the URL" in row.notes


def test_language_variants_fetched_once():
    page = ad.Page.parse("https://dice.fm/jobs", '<a href="/jobs?lng=fr">FR</a><a href="/jobs?lng=es">ES</a>'
                                                 '<a href="/careers/search?lng=fr">Search jobs</a>'
                                                 '<a href="/careers/search?lng=es">Search jobs</a>')
    assert ad.next_pages(page, {"https://dice.fm/jobs"}, careers_hop=False) == ["https://dice.fm/careers/search?lng=fr"]


def test_off_site_careers_hop_but_not_to_social_sites():
    page = ad.Page.parse("https://www.komoot.com/", '<a href="https://bndspn.com/careers-komoot">Careers</a>'
                                                    '<a href="https://www.linkedin.com/company/komoot/jobs">Jobs</a>')
    assert ad.next_pages(page, set(), careers_hop=True) == ["https://bndspn.com/careers-komoot"]


# ------------------------------------------------------------------- JSON-LD and sitemaps
def test_job_posting_json_ld_real_pages():
    assert ad.has_job_posting(ad.Page.parse("https://careers.drink-trip.com/jobs/1", fx("teamtailor_job.html")))
    # Greenhouse's newer job pages carry no JobPosting JSON-LD.
    gh = ad.Page.parse("https://job-boards.greenhouse.io/reddit/jobs/8404176", fx("greenhouse_job_no_jsonld.html"))
    assert not ad.has_job_posting(gh)
    assert ad.fingerprint([gh]).ats == "greenhouse"


def test_job_posting_in_graph_and_type_list():
    html = ('<script type="application/ld+json">{"@graph":[{"@type":"WebPage"},'
            '{"@type":["JobPosting"],"title":"x"}]}</script>')
    assert ad.has_job_posting(ad.Page.parse("https://x.com/", html))
    assert not ad.has_job_posting(ad.Page.parse("https://x.com/", '<script type="application/ld+json">'
                                                                  '{"@type":"Organization"}</script>'))


def test_sitemap_index_prefers_job_children_and_gzip():
    jobs_xml = gzip.compress(b"<urlset><url><loc>https://jobs.x.com/job/London-Account-Manager/123456789/</loc></url>"
                             b"<url><loc>https://jobs.x.com/about</loc></url></urlset>")
    routes = {
        "https://jobs.x.com/robots.txt": "Sitemap: https://jobs.x.com/sitemap_index.xml\n",
        "https://jobs.x.com/sitemap_index.xml": "<sitemapindex><sitemap><loc>https://jobs.x.com/pages.xml</loc></sitemap>"
                                                "<sitemap><loc>https://jobs.x.com/jobs.xml.gz</loc></sitemap></sitemapindex>",
        "https://jobs.x.com/jobs.xml.gz": (200, jobs_xml, {"Content-Type": "application/gzip"}),
    }
    notes: list[str] = []
    s = FakeSession(routes)
    assert ad.check_sitemap(ad.Fetcher(s), "https://jobs.x.com/", notes) == "yes (1 job URLs)"
    assert "https://jobs.x.com/pages.xml" not in s.calls


def test_sitemap_real_bbc():
    is_index, locs = ad.parse_sitemap(fx("bbc_sitemap.xml").encode())
    assert sum(1 for u in locs if ad.job_link_score(u)) > 5


def test_sitemap_missing():
    s = FakeSession({"https://a.com/robots.txt": ""})
    assert ad.check_sitemap(ad.Fetcher(s), "https://a.com/careers", []) == "no sitemap"


@pytest.mark.parametrize("url,is_job", [
    ("https://job-boards.greenhouse.io/reddit/jobs/8404176", True),
    ("https://jobs.lever.co/peppy/0b6c1b0e-1d3f-4b6e-9d58-0d7b6f1f1a11", True),
    ("https://acme.wd3.myworkdayjobs.com/External/job/London/Account-Manager_R123", True),
    ("https://careers.x.com/jobs/senior-account-manager-london", True),
    ("https://careers.x.com/jobs/search", False),
    ("https://careers.x.com/life-at-x/our-people-and-teams", False),
])
def test_job_link_score(url, is_job):
    assert bool(ad.job_link_score(url)) is is_job


# ---------------------------------------------------------------- careers URL lookup
def test_pick_careers_result_skips_boards_and_other_brands():
    results = [
        {"link": "https://www.glassdoor.co.uk/Jobs/Days-Jobs.htm", "title": "Days jobs"},
        {"link": "https://fivepointsbrewing.co.uk/pages/jobs", "title": "Work With Us"},
        {"link": "https://daysbrewing.com/pages/careers", "title": "Careers at Days"},
    ]
    assert ad.pick_careers_result("Days Brewing", results)[0] == "https://daysbrewing.com/pages/careers"
    nb = [{"link": "https://newbalance.wd1.myworkdayjobs.com/careers-uk/job/x", "title": "New Balance"}]
    assert ad.pick_careers_result("Balance Menopause", nb)[0] is None
    lta = [{"link": "https://www.lta.org.uk/about-us/careers/", "title": "LTA jobs"}]
    assert ad.pick_careers_result("Lawn Tennis Association", lta)[0] == "https://www.lta.org.uk/about-us/careers/"
    ats = [{"link": "https://premierleague.pinpointhq.com/", "title": "Jobs at The Premier League"}]
    assert ad.pick_careers_result("Premier League", ats)[0] == "https://premierleague.pinpointhq.com/"


def test_lookup_respects_max_and_records_failures():
    calls = []

    def search(_s, q):
        calls.append(q)
        if "Boom" in q:
            raise RuntimeError("x")
        return [{"link": "https://www.acme.com/careers", "title": "Careers at Acme"}]

    brands = [{"name": "Acme", "sector": "fashion"}, {"name": "Boom"}, {"name": "Third"}]
    out = ad.lookup_careers_urls(None, brands, {"Boom": "drinks"}, 2, search=search)
    assert calls == ["Acme fashion careers", "Boom drinks careers"]
    assert out["Acme"]["url"] == "https://www.acme.com/careers"
    assert out["Boom"]["url"] is None and "search failed" in out["Boom"]["note"]


def test_careers_table_round_trip(tmp_path):
    p = tmp_path / "careers_urls.yaml"
    p.write_text("# header kept\nOld: {url: null}\n")
    table = {"Pip & Nut": {"url": "https://pipandnut.com/", "source": "manual"}, "Grind": {"url": None, "hint": "coffee"}}
    ad.save_careers_table(p, table)
    assert p.read_text().startswith("# header kept\n")
    assert ad.load_careers_table(p) == table
    brand = {"name": "Grind", "careers_url": "https://grind.co.uk/careers"}
    assert ad.careers_url_for(brand, table) == ("https://grind.co.uk/careers", "config")
    assert ad.careers_url_for({"name": "Grind"}, table) == (None, "none")


# ------------------------------------------------------------------------------ report
def test_report_and_summary(tmp_path):
    rows = [ad.Row("Nike", "fitness_sport", "https://careers.nike.com/", "manual", "avature", "high"),
            ad.Row("BBC", "media", "https://careers.bbc.co.uk/", "manual", "successfactors", "medium", "yes"),
            ad.Row("Komoot", "fitness_sport", "https://www.komoot.com/", "manual", notes="a | b")]
    paths = ad.write_report(rows, tmp_path, date(2026, 12, 9))
    assert paths["csv"].read_text().splitlines()[0].startswith(
        "brand,careers_url,detected_ats,confidence,json_ld,sitemap,notes")
    md = paths["md"].read_text()
    assert "| avature | 1 | no | Nike |" in md and "a \\| b" in md
    assert [a for a, *_ in ad.summary(rows)][-1] == "unknown"
    text = ad.format_summary(rows)
    assert "Unknown (1): Komoot" in text


def test_cli_wired(cfg):
    from devops_radar.main import _parser

    args = _parser().parse_args(["ats-detect", "--lookup", "5", "--brand", "Nike"])
    assert args.cmd == "ats-detect" and args.lookup == 5 and args.brand == ["Nike"]
