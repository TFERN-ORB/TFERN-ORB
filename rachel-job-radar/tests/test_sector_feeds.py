"""Sector feeds (phase 6). Fixtures are trimmed copies of real pages from December 2026."""
from datetime import datetime, timezone
from pathlib import Path

from radar.sources import SourceContext, sector_feeds as sf

FIX = Path(__file__).parent / "fixtures"


def read(name):
    return (FIX / name).read_text()


class Resp:
    def __init__(self, text):
        self.text = text


class FakeSession:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def request(self, method, url, **kw):
        self.calls.append(url)
        for key, body in self.routes.items():
            if key in url:
                return Resp(body)
        raise AssertionError(url)


def test_sitemap_and_slug():
    entries = sf.sitemap_entries(read("sector_jac_sitemap.xml"))
    assert entries and all(u.startswith("https://www.jobs.ac.uk/job/") for u, _ in entries)
    assert sf.slug_title("https://x/job/DTV353/growth-membership-manager") == "growth membership manager"
    assert sf.slug_title("https://x/opportunity/62508-senior-customer-success-manager-at-beam",
                         strip_at=True) == "senior customer success manager"
    fam = ["partnership", "account manag"]
    assert sf.slug_ok("head of partnerships", fam, [])
    assert not sf.slug_ok("phd studentship in partnership with industry", fam, ["phd"])


def test_etc_list_keeps_recent_opportunities_only():
    s = FakeSession({"sitemap.xml": read("sector_etc_sitemap.xml")})
    since = datetime(2026, 11, 9, tzinfo=timezone.utc)
    listed = sf._etc_list(s, {}, since)
    urls = [u for u, _ in listed]
    assert any("at-beam" in u for u in urls)
    assert not any("oldco" in u for u in urls)            # lastmod before the window
    assert not any("/organisation/" in u for u in urls)


def test_etc_page():
    job = sf.etc_page(read("sector_etc_beam.html"), "https://www.escapethecity.org/opportunity/62508-x")
    assert job.employer == "Beam" and job.title == "Senior Customer Success Manager"
    assert job.source == "escape_the_city" and "United Kingdom" in job.location_raw
    assert job.salary_text and "60" in job.salary_text and not job.salary_stated  # parsed in phase 7
    assert job.description_text and job.posted_at
    assert job.apply_url and "utm_" not in job.apply_url


def test_jac_page_reads_jobposting():
    job = sf.jac_page(read("sector_jac_growth.html"), "https://www.jobs.ac.uk/job/DTV353/x")
    assert job.employer == "The University of Edinburgh"
    assert job.title == "Growth & Membership Manager"
    assert job.salary_stated and job.salary_min == 35302 and job.salary_max == 40704
    assert job.closing_date.isoformat() == "2026-12-15"
    assert "Edinburgh" in job.location_raw and not job.is_london


def test_gsj_listing_and_page():
    listed = sf.gsj_listing(read("sector_gsj_listing.html"))
    assert len(listed) == 3 and all(t for _, t in listed)
    assert listed[0][0].startswith("https://www.globalsportsjobs.com/jobs/")
    job = sf.gsj_page(read("sector_gsj_job.html"), listed[0][0])
    assert job.employer == "Genius Sports" and job.salary_currency == "USD"
    assert not job.salary_stated                               # non-GBP pay isn't used


def test_source_skips_known_urls_and_filters(monkeypatch, cfg):
    cfg.sources["sector_feeds"] = {"feeds": ["escape_the_city", "nope"]}
    s = FakeSession({"sitemap.xml": read("sector_etc_sitemap.xml"),
                     "62508-senior-customer-success": read("sector_etc_beam.html")})
    monkeypatch.setattr(sf.PoliteSession, "from_config", classmethod(lambda cls, h: s))
    monkeypatch.setattr(sf, "utcnow", lambda: datetime(2026, 12, 9, tzinfo=timezone.utc))
    ctx = SourceContext(lookback_days=30)
    jobs = list(sf.sector_feeds_source(cfg, ctx))
    assert [j.employer for j in jobs] == ["Beam"]
    assert ctx.stats["escape_the_city_fetched"] == 1 and not ctx.errors

    s.calls.clear()
    ctx = SourceContext(lookback_days=30, known_url=lambda u: "62508" in u)
    assert list(sf.sector_feeds_source(cfg, ctx)) == []
    assert not any("62508" in u for u in s.calls)              # page not fetched again


def test_feed_failure_is_recorded_not_raised(monkeypatch, cfg):
    cfg.sources["sector_feeds"] = {"feeds": ["jobs_ac_uk"]}
    s = FakeSession({})
    monkeypatch.setattr(sf.PoliteSession, "from_config", classmethod(lambda cls, h: s))
    ctx = SourceContext(lookback_days=30)
    list(sf.sector_feeds_source(cfg, ctx))
    assert "sector:jobs_ac_uk" in ctx.errors
