"""Adzuna and Reed sources. Fixtures are SYNTHETIC (built from documented fields) until
real API keys exist; swap in real responses then."""
import json
from datetime import date
from pathlib import Path

import pytest

from devops_radar.sources import SourceContext, adzuna, jobboards, reed

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


class FakeSession:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get_json(self, url, params=None, auth=None, **kw):
        self.calls.append({"url": url, "params": params or {}, "auth": auth})
        for key, payload in self.routes.items():
            if key in url:
                return payload
        raise AssertionError(url)


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "ID123")
    monkeypatch.setenv("ADZUNA_APP_KEY", "KEY456")
    monkeypatch.setenv("REED_API_KEY", "REEDKEY")


def patch_session(monkeypatch, routes):
    s = FakeSession(routes)
    monkeypatch.setattr(jobboards.PoliteSession, "from_config", classmethod(lambda cls, h: s))
    return s


def one_query(cfg, name):
    """Synthetic fixtures hold AM-style roles at brands from Rachel's radar (phase 5 swaps in
    DevOps ones); the reader logic under test is the same."""
    from conftest import RECORDED_FAMILY

    cfg.sources[name] = {**cfg.sources[name], "terms": ["client partner"], "locations": ["London"]}
    cfg.criteria["title_family"] = RECORDED_FAMILY + ["client partner"]
    cfg.brands[:] = [{"name": "Strava", "ats": "ashby", "slug": "strava", "sector": "fitness_sport"},
                     {"name": "Peppy", "ats": "lever_eu", "slug": "peppy", "sector": "health"}]


def test_adzuna(cfg, keys, monkeypatch):
    s = patch_session(monkeypatch, {"api.adzuna.com": load("adzuna_search_synthetic.json")})
    one_query(cfg, "adzuna")
    jobs = list(jobboards.adzuna_source(cfg, SourceContext(lookback_days=30)))
    call = s.calls[0]
    # keys travel as params, never inside the URL
    assert "KEY456" not in call["url"] and call["params"]["app_key"] == "KEY456"
    # no pay floor in the query: Senior+ roles pass the pay rule at any pay (Tom, 2026-12-11)
    assert call["params"]["where"] == "London" and "salary_min" not in call["params"]
    assert call["params"]["max_days_old"] == 30 and call["params"]["sort_by"] == "date"
    by = {j.employer: j for j in jobs}
    assert set(by) == {"Strava", "Hays"}  # Software Engineer dropped by title
    assert by["Strava"].is_target_brand and by["Strava"].sector == "fitness_sport"
    assert by["Strava"].salary_stated and by["Strava"].salary_min == 60000
    assert by["Strava"].rejected_reason is None and by["Strava"].work_pattern == "hybrid"
    assert by["Hays"].employer_type == "recruitment_agency" and by["Hays"].rejected_reason
    assert not by["Hays"].salary_stated  # Adzuna's predicted salary is not a stated salary


def test_adzuna_remote_query_has_no_where(cfg, keys, monkeypatch):
    s = patch_session(monkeypatch, {"api.adzuna.com": {"results": []}})
    cfg.sources["adzuna"] = {**cfg.sources["adzuna"], "terms": ["account manager"], "locations": [None]}
    list(jobboards.adzuna_source(cfg, SourceContext(lookback_days=30)))
    assert "where" not in s.calls[0]["params"] and s.calls[0]["params"]["what"] == "account manager remote"


def test_reed(cfg, keys, monkeypatch):
    s = patch_session(monkeypatch, {"/search": load("reed_search_synthetic.json"),
                                    "/jobs/900001": load("reed_detail_synthetic.json")})
    one_query(cfg, "reed")
    jobs = list(jobboards.reed_source(cfg, SourceContext(lookback_days=30)))
    search = s.calls[0]
    assert search["auth"] == ("REEDKEY", "") and search["params"]["postedByDirectEmployer"] == "true"
    assert "minimumSalary" not in search["params"] and search["params"]["locationName"] == "London"
    # detail fetched only for the direct-employer job: not the agency, not the stale one
    assert [c["url"] for c in s.calls[1:]] == ["https://www.reed.co.uk/api/1.0/jobs/900001"]
    by = {j.employer: j for j in jobs}
    assert set(by) == {"Peppy", "Michael Page"}  # Old Co is outside the 30-day window
    p = by["Peppy"]
    assert p.apply_url == "https://jobs.eu.lever.co/peppy/abc"  # employer's own link
    assert (p.salary_min, p.salary_max, p.salary_period) == (58000, 65000, "annual")
    assert p.closing_date == date(2027, 1, 5) and p.work_pattern == "hybrid"
    assert "<" not in p.description_text and p.is_target_brand
    assert by["Michael Page"].rejected_reason


def test_reed_date():
    assert reed.reed_date("05/01/2027").date() == date(2027, 1, 5)
    assert reed.reed_date("bad") is None


def test_boards_skipped_without_keys(cfg, monkeypatch):
    for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "REED_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    from devops_radar import sources

    monkeypatch.setattr(sources, "REGISTRY", {"adzuna": jobboards.adzuna_source, "reed": jobboards.reed_source})
    assert sources.enabled_sources(cfg) == {}
