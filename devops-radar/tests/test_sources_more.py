"""Fixture tests for the phase 3 readers (saved real responses, no network)."""
import json
from pathlib import Path

import pytest

from devops_radar.sources import brands, oracle, successfactors, workday
from devops_radar.sources.successfactors import split_title

FIX = Path(__file__).parent / "fixtures"


def load(name):
    p = FIX / name
    return json.loads(p.read_text()) if name.endswith(".json") else p.read_text()


class Resp:
    def __init__(self, text):
        self.text = text


class Fake:
    """Routes GET/POST by URL substring; records every URL."""

    def __init__(self, routes):
        self.routes, self.urls = routes, []

    def _find(self, url):
        self.urls.append(url)
        for key, payload in self.routes.items():
            if key in url:
                return payload
        raise AssertionError(f"unexpected url {url}")

    def get_json(self, url, **kw):
        return self._find(url)

    def post_json(self, url, body, **kw):
        return self._find(url)

    def request(self, method, url, **kw):
        return Resp(self._find(url))


@pytest.fixture
def family():
    from conftest import RECORDED_FAMILY

    return RECORDED_FAMILY


def run(brand, routes, family):
    s = Fake(routes)
    src, jobs, total = brands.fetch_brand(s, brand, family)
    return s, src, jobs, total


def test_workday_detail_only_for_kept(family):
    brand = {"name": "Abercrombie & Fitch", "ats": "workday", "sector": "fashion",
             "url": "https://abercrombie.wd108.myworkdayjobs.com/anf"}
    det = load("workday_anf_detail.json")
    s, src, jobs, total = run(brand, {"/jobs": load("workday_anf_list.json"), "/job/": det}, family)
    assert src == "workday" and total == 3
    # every search term is a POST to .../wday/cxs/abercrombie/anf/jobs
    assert all(u == "https://abercrombie.wd108.myworkdayjobs.com/wday/cxs/abercrombie/anf/jobs"
               for u in s.urls if u.endswith("/jobs"))
    # none of the 3 titles is in the role family -> no detail calls, nothing kept
    assert not [u for u in s.urls if "/job/" in u] and jobs == []


def test_workday_to_job():
    raw = load("workday_anf_list.json")["jobPostings"][0]
    det = load("workday_anf_detail.json")
    j = workday.to_job(raw, "Abercrombie & Fitch", "fashion", get_detail=lambda _: det,
                       board_url="https://abercrombie.wd108.myworkdayjobs.com/anf")
    assert j.is_london and j.url.startswith("https://abercrombie.wd108.myworkdayjobs.com/")
    assert len(j.description_text) > 200 and "<" not in j.description_text


def test_workday_url_parsing():
    assert workday.parse_url("https://abercrombie.wd108.myworkdayjobs.com/en-US/anf") == (
        "https://abercrombie.wd108.myworkdayjobs.com", "abercrombie", "anf")
    assert workday.list_fields({"title": "X", "locationsText": "3 Locations"}) == ("X", None)


def test_teamtailor(family):
    brand = {"name": "Huel", "ats": "teamtailor", "sector": "fitness_sport", "url": "https://careers.huel.com"}
    s, src, jobs, total = run(brand, {"/jobs.rss": load("teamtailor_huel.rss")}, family)
    assert s.urls == ["https://careers.huel.com/jobs.rss"] and total == 2
    assert [j.title for j in jobs] == ["National Account Manager - Wholesale"]
    j = jobs[0]
    assert j.work_pattern == "hybrid" and "United Kingdom" in j.location_raw
    assert j.url.startswith("https://careers.huel.com/jobs/") and j.posted_at is not None


def test_recruitee(family):
    brand = {"name": "Tony's Chocolonely", "ats": "recruitee", "sector": "other", "url": "https://jobs.tonyschocolonely.com"}
    s, src, jobs, total = run(brand, {"/api/offers/": load("recruitee_tonys.json")}, family)
    assert total == 2
    offers = load("recruitee_tonys.json")["offers"]
    from devops_radar.sources import recruitee
    j = recruitee.to_job(offers[0], "Tony's Chocolonely", "other")
    assert j.salary_stated and j.salary_min == 68000 and j.salary_currency == "EUR"
    assert j.work_pattern == "hybrid" and j.contract_type == "Fixed term"


def test_personio(family):
    brand = {"name": "Minor Figures", "ats": "personio", "sector": "other", "url": "https://minor-figures.jobs.personio.com"}
    s, src, jobs, total = run(brand, {"/xml": load("personio_minorfigures.xml")}, family)
    assert s.urls == ["https://minor-figures.jobs.personio.com/xml?language=en"] and total >= 1
    # Business Development Manager is sales: not in the role family
    assert all("Business Development" not in j.title for j in jobs)


def test_workable(family):
    brand = {"name": "Third Space Learning", "ats": "workable", "sector": "education", "slug": "thirdspacelearning"}
    s, src, jobs, total = run(brand, {"widget/accounts/thirdspacelearning": load("workable_tsl.json")}, family)
    assert "details=true" in s.urls[0] and total == 2
    # "Founding Account Manager, US" is in the family but not in the UK
    assert jobs == []
    from devops_radar.sources import workable
    j = workable.to_job(load("workable_tsl.json")["jobs"][1], "Third Space Learning", "education")
    assert j.is_london and len(j.description_text) > 200


def test_successfactors_is_partial_and_parses(family):
    assert successfactors.PARTIAL is True
    brand = {"name": "Burberry", "ats": "successfactors", "sector": "fashion", "url": "https://burberrycareers.com"}
    s, src, jobs, total = run(brand, {"/services/rss/job/": load("successfactors_burberry.rss")}, family)
    assert total == 4  # same items from every feed are merged, not double-counted
    assert s.urls[0] == "https://burberrycareers.com/services/rss/job/?locale=en_GB"
    assert any("keywords=account+manager" in u for u in s.urls)
    raws = successfactors.fetch(Fake({"/services/rss/job/": load("successfactors_burberry.rss")}), "https://burberrycareers.com")
    assert all("utm_" not in r["link"] for r in raws)


@pytest.mark.parametrize("raw,expect", [
    ("Client Advisor FTC (Brussels (Capital), , BE)", ("Client Advisor FTC", "Brussels (Capital), , BE")),
    ("Store Manager (Manchester, , GB)", ("Store Manager", "Manchester, , GB")),
    ("No location", ("No location", "")),
])
def test_split_title(raw, expect):
    assert split_title(raw) == expect


def test_partial_source_never_closes(store, cfg, tmp_path, monkeypatch):
    """A job missing from a partial feed (SuccessFactors) must stay live."""
    from devops_radar import sources
    from devops_radar.emailer import DryRunSender
    from devops_radar.models import Job
    from devops_radar.pipeline import run_daily

    j = Job(source="successfactors", url="https://x/1", employer="Burberry", title="Client Partner",
            location_raw="London", status="live")
    store.upsert_seen(j)
    monkeypatch.setattr(brands, "FETCHERS", {"successfactors": (successfactors, None, "successfactors")})
    monkeypatch.setattr(successfactors, "fetch", lambda *a, **k: [])
    cfg.brands[:] = [{"name": "Burberry", "ats": "successfactors", "url": "https://burberrycareers.com", "sector": "fashion"}]
    monkeypatch.setitem(sources.REGISTRY, "target_brands", brands.target_brands)
    run_daily(store, cfg, DryRunSender(tmp_path), dry_run=True)
    assert store.get(j.id).status == "live"


def test_oracle(family):
    url = "https://fa-eqid-saasfaprod1.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1"
    assert oracle.parse_url(url) == ("https://fa-eqid-saasfaprod1.fa.ocs.oraclecloud.com", "CX_1")
    lst, det = load("oracle_ms_list.json"), load("oracle_ms_detail.json")
    raw = lst["items"][0]["requisitionList"][0]
    j = oracle.to_job(raw, "Marks & Spencer", "retail", get_detail=lambda _: det["items"][0], board_url=url)
    assert j.url == f"{url}/job/{raw['Id']}"
    assert "United Kingdom" in j.location_raw and len(j.description_text) > 100
    assert j.closing_date is None or j.closing_date.year >= 2026
    s = Fake({"recruitingCEJobRequisitions": lst})
    oracle.fetch(s, url, terms=["account manager"])
    assert 'keyword=%22account%20manager%22' in s.urls[0] and "siteNumber=CX_1" in s.urls[0]
