"""X-ray search source (phase 5). serpapi_*.json are REAL SerpApi responses (December 2026),
trimmed to the search parameters and organic results."""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from radar.sources import SourceContext, search_xray as xr
from radar.store import utcnow

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


@pytest.mark.parametrize("url,expected", [
    ("https://job-boards.greenhouse.io/beauhurst/jobs/8927026002", ("greenhouse", "beauhurst")),
    ("https://job-boards.greenhouse.io/modulrfinance/jobs/8972134002?gh_jid=8972134002",
     ("greenhouse", "modulrfinance")),
    ("https://boards.greenhouse.io/Strava/jobs/123", ("greenhouse", "strava")),
    ("https://job-boards.eu.greenhouse.io/acme/jobs/42", ("greenhouse_eu", "acme")),
    ("https://jobs.lever.co/zeneducate/7065a9bf-0e3b-48b0-a90d-49b6abb1a936", ("lever", "zeneducate")),
    ("https://jobs.eu.lever.co/peppy/7065a9bf-0e3b-48b0-a90d-49b6abb1a936/apply", ("lever_eu", "peppy")),
    ("https://jobs.ashbyhq.com/Multiverse/1c2d3e4f-0000-1111-2222-333344445555", ("ashby", "Multiverse")),
    ("https://apply.workable.com/tsl/j/ABC123DEF/", ("workable", "tsl")),
    ("https://anf.wd1.myworkdayjobs.com/en-US/careers/job/London/Account-Manager_R123",
     ("workday", "https://anf.wd1.myworkdayjobs.com/careers")),
    ("https://huel.teamtailor.com/jobs/123456-client-success-manager", ("teamtailor", "https://huel.teamtailor.com")),
    # not job pages / not readable
    ("https://jobs.lever.co/zeneducate?location=London", None),
    ("https://job-boards.greenhouse.io/beauhurst", None),
    ("https://uk.indeed.com/q-account-manager-l-london-jobs.html", None),
    ("https://www.glassdoor.co.uk/Job/jobs.htm", None),
    ("https://apply.workable.com/api/v1/widget/accounts/tsl", None),
])
def test_parse_ats_url(url, expected):
    assert xr.parse_ats_url(url) == expected


def test_real_results_parse():
    gh = [xr.parse_ats_url(r["link"]) for r in load("serpapi_greenhouse.json")["organic_results"]]
    assert all(gh) and {b for _, b in gh} >= {"beauhurst", "reddit", "braze", "modulrfinance"}
    lv = [xr.parse_ats_url(r["link"]) for r in load("serpapi_lever.json")["organic_results"]]
    assert lv.count(None) == 1  # the board's own listing page, not a job
    assert ("lever", "octoenergy") in lv


def test_names():
    assert xr.clean_title("Strava Jobs") == "Strava"
    assert xr.clean_title("Careers at Zen Educate") == "Zen Educate"
    assert xr.clean_title("Jobs - Octopus Energy Group") == "Octopus Energy Group"
    assert xr.clean_title("Right Formula LTD | Careers") == "Right Formula LTD"
    assert xr.pretty_slug("zen-educate") == "Zen Educate"
    assert xr.pretty_slug("https://huel.teamtailor.com") == "Huel"


def test_target_brand_boards_match_across_spellings(cfg):
    known = xr.target_boards(cfg)
    assert xr._canon("greenhouse", "flohealth") in known
    assert xr._canon("greenhouse_eu", "FloHealth") in known          # region variant, case
    assert xr._canon("lever", "peppy") in known                       # Peppy is lever_eu


SC = {"monthly_budget": 250, "reserve": 15, "max_searches_per_run": 8, "deep_max_searches": 24}
TODAY = date(2026, 12, 9)


def acct(left, renew=date(2027, 1, 9)):
    return {"total_searches_left": left, "plan_renewal_date": renew.isoformat()}


@pytest.mark.parametrize("account,used_today,used_30d,deep,expected", [
    (acct(247), 0, 3, False, 7),            # (247-15)/31 days = 7
    (acct(247), 5, 3, False, 2),            # already 5 today: 2 more
    (acct(247), 7, 3, False, 0),            # today's share spent: hand re-runs cost nothing
    (acct(250, TODAY + timedelta(days=1)), 0, 0, False, 8),   # renews tomorrow: capped per run
    (acct(20), 0, 230, False, 0),           # (20-15)/31 = 0
    (acct(247), 0, 3, True, 24),            # backfill: one rotation
    (acct(30), 0, 220, True, 15),           # backfill never touches the reserve
    (None, 0, 0, False, 7),                 # account call failed: local log, 30-day window
    (None, 0, 240, False, 0),
    (acct(200), 0, 245, False, 0),          # local log stricter than the account: obey it
])
def test_search_allowance(account, used_today, used_30d, deep, expected):
    n, info = xr.search_allowance(SC, account, used_today, used_30d, TODAY, deep)
    assert n == expected and info["allowed_this_run"] == expected


def test_pick_queries_rotates_oldest_first():
    qs = ["a", "b", "c", "d"]
    assert xr.pick_queries(qs, {}, 2) == ["a", "b"]
    assert xr.pick_queries(qs, {"a": "2026-12-08", "b": "2026-12-08"}, 2) == ["c", "d"]
    assert xr.pick_queries(qs, {"a": "2026-12-07", "b": "2026-12-08", "c": "2026-12-09",
                                "d": "2026-12-09"}, 2) == ["a", "b"]
    assert xr.pick_queries(qs, {}, 0) == []


# --- whole source, offline -------------------------------------------------------------
class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeSession:
    def __init__(self, account, search):
        self.account, self.search, self.calls = account, search, []

    def get_json(self, url, params=None, **kw):
        self.calls.append({"url": url, "params": params or {}})
        if url.endswith("account.json"):
            return self.account
        if url.endswith("search.json"):
            return self.search
        if url.endswith("/jobs?content=true"):
            return load("greenhouse_flohealth.json")
        if "/v1/boards/" in url:
            slug = url.rsplit("/", 1)[-1]
            return {"name": {"modulrfinance": "Modulr"}.get(slug, slug.title())}
        raise AssertionError(url)

    def request(self, method, url, **kw):
        raise AssertionError(url)


@pytest.fixture
def xcfg(cfg, monkeypatch):
    monkeypatch.setenv("SERPAPI_KEY", "SECRETKEY")
    cfg.sources["search_xray"] = {**cfg.sources["search_xray"], "sites": ["job-boards.greenhouse.io"],
                                  "term_groups": [["account manager", "client success"]]}
    cfg.brands.append({"name": "Beauhurst", "ats": "greenhouse", "slug": "beauhurst", "sector": "other"})
    return cfg


def run(cfg, store, session, monkeypatch):
    monkeypatch.setattr(xr.PoliteSession, "from_config", classmethod(lambda cls, h: session))
    ctx = SourceContext(lookback_days=30, store=store)
    return list(xr.search_xray(cfg, ctx)), ctx


def test_source_end_to_end(xcfg, store, monkeypatch):
    renew = (utcnow() + timedelta(days=31)).date()
    s = FakeSession(acct(247, renew), load("serpapi_greenhouse.json"))
    jobs, ctx = run(xcfg, store, s, monkeypatch)

    # the key only ever travels as a param
    assert all("SECRETKEY" not in c["url"] for c in s.calls)
    searches = [c for c in s.calls if c["url"].endswith("search.json")]
    assert len(searches) == 1 and searches[0]["params"]["api_key"] == "SECRETKEY"
    assert searches[0]["params"]["tbs"] == "qdr:m"
    assert store.xray_searches_since(utcnow() - timedelta(hours=1)) == 1

    # 10 results, 8 boards; Beauhurst is a target brand (read by its own source) -> 7 boards
    boards = {b["board"]: b for b in store.xray_boards_hit_since(utcnow() - timedelta(days=1))}
    assert "beauhurst" not in boards and len(boards) == 7
    assert boards["modulrfinance"]["employer"] == "Modulr"

    # each board is the Flo fixture: one London role-family job per board
    assert len(jobs) == 7 and ctx.stats["xray_jobs"] == 7
    j = next(j for j in jobs if j.employer == "Modulr")
    assert j.source == "greenhouse" and not j.is_target_brand
    assert j.raw_json["found_via"] == "search_xray" and "Partnerships" in j.title
    assert ("greenhouse", "Modulr") in ctx.boards_ok
    assert not ctx.errors


def test_no_budget_still_rereads_known_boards(xcfg, store, monkeypatch):
    renew = (utcnow() + timedelta(days=31)).date()
    run(xcfg, store, FakeSession(acct(247, renew), load("serpapi_greenhouse.json")), monkeypatch)
    s = FakeSession(acct(16, renew), {"error": "should not be called"})
    jobs, ctx = run(xcfg, store, s, monkeypatch)
    assert not [c for c in s.calls if c["url"].endswith("search.json")]
    assert len(jobs) == 7 and ctx.stats["xray_searches"] == 0


def test_failed_search_logged_and_run_continues(xcfg, store, monkeypatch):
    renew = (utcnow() + timedelta(days=31)).date()
    s = FakeSession(acct(247, renew), {"error": "Invalid API key."})
    jobs, ctx = run(xcfg, store, s, monkeypatch)
    assert jobs == [] and any(k.startswith("xray:site:") for k in ctx.errors)
    assert "SECRETKEY" not in json.dumps(ctx.errors)
    assert store.xray_searches_since(utcnow() - timedelta(hours=1)) == 1  # counted anyway


def test_account_failure_falls_back_to_local_log(xcfg, store, monkeypatch):
    s = FakeSession({"error": "boom"}, load("serpapi_greenhouse.json"))
    jobs, ctx = run(xcfg, store, s, monkeypatch)
    assert "xray:account" in ctx.errors and len(jobs) == 7


def test_new_south_wales_is_not_uk():
    from radar.sources.common import is_relevant_location

    assert not is_relevant_location("Sydney, New South Wales, Australia")
    assert is_relevant_location("Cardiff, Wales")


def test_query_rotation_covers_every_site_and_title_group(cfg):
    sc = cfg.sources["search_xray"]
    qs = xr.build_queries(sc)
    assert len(qs) == len(set(qs)) == len(sc["sites"]) * len(sc["term_groups"]) * len(sc["places"])
    # client services and partnerships lead the first day's searches
    day1 = " ".join(qs[: sc["max_searches_per_run"]])
    assert '"client services"' in day1 and '"partnerships manager"' in day1
    # a day's searches use different sites
    assert len({q.split()[0] for q in qs[:7]}) == 7


def test_title_family_covers_client_and_partnership_titles(cfg):
    from radar.sources.common import title_in_family

    fam = cfg.criteria["title_family"]
    for t in ["Client Services Manager", "Senior Client Manager", "Client Lead", "Associate Client Director",
              "Head of Partnerships", "Brand Partnerships Lead", "Client Development Manager",
              "Strategic Partnerships Manager", "Head of Client Services"]:
        assert title_in_family(t, fam), t
