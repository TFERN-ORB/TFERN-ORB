import json
from pathlib import Path

import pytest

from devops_radar.sources import ashby, brands, greenhouse, lever
from devops_radar.sources.common import html_to_text, is_relevant_location, title_in_family

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


class FakeSession:
    def __init__(self, payload):
        self.payload, self.urls = payload, []

    def get_json(self, url, **kw):
        self.urls.append(url)
        return self.payload


@pytest.fixture
def family():
    from conftest import RECORDED_FAMILY

    return RECORDED_FAMILY


def test_greenhouse(family):
    s = FakeSession(load("greenhouse_flohealth.json"))
    src, jobs, total = brands.fetch_brand(s, {"name": "Flo Health", "ats": "greenhouse", "slug": "flohealth", "sector": "womens_health"}, family)
    assert s.urls == ["https://boards-api.greenhouse.io/v1/boards/flohealth/jobs?content=true"]
    assert src == "greenhouse" and total == 3
    # Engineering Manager (wrong family) and Physician (US) are dropped
    assert [j.title for j in jobs] == ["Lead Product Operations Manager, Strategic Partnerships"]
    j = jobs[0]
    assert j.is_london and j.status == "live" and j.sector == "womens_health"
    assert j.url.startswith("https://job-boards.greenhouse.io/flohealth/jobs/")
    assert "<" not in j.description_text and "Flo" in j.description_text
    assert "content" not in j.raw_json


def test_greenhouse_eu_host():
    s = FakeSession({"jobs": []})
    greenhouse.fetch(s, "x", "eu")
    assert s.urls[0].startswith("https://boards-api.eu.greenhouse.io/")


def test_lever_eu(family):
    s = FakeSession(load("lever_peppy.json"))
    src, jobs, total = brands.fetch_brand(s, {"name": "Peppy", "ats": "lever_eu", "slug": "peppy", "sector": "womens_health"}, family)
    assert s.urls == ["https://api.eu.lever.co/v0/postings/peppy?mode=json"]
    assert src == "lever" and total == 2
    assert [j.title for j in jobs] == ["Partnerships Manager"]
    j = jobs[0]
    assert j.work_pattern == "hybrid" and j.is_london
    assert j.posted_at is not None and j.url.startswith("https://jobs.eu.lever.co/peppy/")


def test_lever_salary_range():
    raw = load("lever_peppy.json")[1]
    raw = {**raw, "salaryRange": {"min": 60000, "max": 70000, "currency": "GBP", "interval": "per-year-salary"}}
    j = lever.to_job(raw, "Peppy", "womens_health")
    assert (j.salary_min, j.salary_max, j.salary_period, j.salary_stated) == (60000, 70000, "annual", True)


def test_ashby(family):
    s = FakeSession(load("ashby_multiverse.json"))
    src, jobs, total = brands.fetch_brand(s, {"name": "Multiverse", "ats": "ashby", "slug": "multiverse", "sector": "education"}, family)
    assert total == 3 and jobs == []  # Account Executive is sales: not in the role family
    j = ashby.to_job(load("ashby_multiverse.json")["jobs"][0], "Multiverse", "education")
    assert j.work_pattern in {"hybrid", "remote", "onsite"} and j.is_london


def test_ashby_compensation():
    raw = load("ashby_multiverse.json")["jobs"][0]
    raw = {**raw, "compensation": {"compensationTierSummary": "£60K – £70K", "summaryComponents": [
        {"compensationType": "Salary", "interval": "1 YEAR", "currencyCode": "GBP", "minValue": 60000, "maxValue": 70000}]}}
    j = ashby.to_job(raw, "Multiverse", "education")
    assert (j.salary_min, j.salary_max, j.salary_period, j.salary_text) == (60000, 70000, "annual", "£60K – £70K")


@pytest.mark.parametrize("title,ok", [
    ("Senior DevOps Engineer", True), ("Platform Engineer (Azure)", True),
    ("Site Reliability Engineer", True), ("SRE Lead", True), ("Cloud Engineer", True),
    ("Infrastructure Engineer – Azure", True), ("Kubernetes Engineer", True),
    ("Cloud Platform Lead", True), ("Cloud Infrastructure Lead", True),
    ("Principal Platform Engineering Lead", True), ("Azure DevOps Engineer (12m FTC)", True),
    ("DevSecOps Engineer", True), ("Lead Azure Engineer", True),
    ("Software Engineer", False), ("Data Engineer", False), ("Account Manager", False),
    ("Network Engineer", False), ("Cloud Sales Specialist", False),
])
def test_title_family(cfg, title, ok):
    assert title_in_family(title, cfg.criteria["title_family"]) is ok


@pytest.mark.parametrize("loc,ok", [
    ("London", True), ("Remote (UK)", True), ("Manchester, England", True), ("UK", True),
    ("United States", False), ("Vilnius | Poland", False), ("Remote", False), ("Remote - EMEA", False),
])
def test_location(loc, ok):
    assert is_relevant_location(loc) is ok


def test_html_to_text_double_escaped():
    assert html_to_text("&lt;p&gt;Hello &amp;amp; bye&lt;/p&gt;") == "Hello & bye"


def test_hourly_pay_is_annualised():
    raw = load("lever_peppy.json")[1]
    raw = {**raw, "salaryRange": {"min": 13.45, "max": 13.45, "currency": "GBP", "interval": "per-hour-wage"}}
    j = lever.to_job(raw, "Mulberry", "fashion")
    assert (j.salary_min, j.salary_period) == (26228, "hourly")


def test_bad_job_does_not_sink_board(family):
    good = load("lever_peppy.json")
    s = FakeSession(good + [{"id": "x"}])  # malformed posting
    bad = []
    _, jobs, total = brands.fetch_brand(s, {"name": "Peppy", "ats": "lever_eu", "slug": "peppy"}, family, bad)
    assert total == 3 and len(jobs) == 1 and len(bad) == 1


class RoutedSession:
    """Returns a payload by URL substring."""

    def __init__(self, routes):
        self.routes, self.urls = routes, []

    def get_json(self, url, **kw):
        self.urls.append(url)
        for key, payload in self.routes.items():
            if key in url:
                return payload
        raise AssertionError(f"unexpected url {url}")


def test_smartrecruiters_fetches_detail_only_for_kept_jobs(family):
    detail = load("smartrecruiters_asos_detail.json")
    s = RoutedSession({"/postings?": load("smartrecruiters_asos_list.json"), "/postings/": detail})
    src, jobs, total = brands.fetch_brand(s, {"name": "ASOS", "ats": "smartrecruiters", "slug": "asos", "sector": "fashion"}, family)
    assert src == "smartrecruiters" and total == 2
    assert "country=gb" in s.urls[0]
    # Buying Assistant is outside the role family: no detail call for it
    assert len([u for u in s.urls if "/postings/" in u]) == 1
    assert [j.title for j in jobs] == ["Account Management Assistant (ASOS Partner Fulfilment)"]
    j = jobs[0]
    assert j.is_london and j.url.startswith("https://jobs.smartrecruiters.com/ASOS/")
    assert len(j.description_text) > 500 and "<" not in j.description_text


def test_errors_never_show_query_or_params(monkeypatch):
    """Keys passed as params must not appear in exception text (runs table is committed)."""
    import requests as rq

    from devops_radar.sources.http import PoliteSession

    class R:
        status_code = 401

    s = PoliteSession(delay=0, retries=0)
    monkeypatch.setattr(s.s, "request", lambda *a, **k: R())
    with pytest.raises(rq.HTTPError) as e:
        s.request("GET", "https://api.example.com/search?app_key=SECRET", params={"app_id": "SECRET2"})
    assert "SECRET" not in str(e.value) and "api.example.com/search" in str(e.value)

    def boom(*a, **k):
        raise rq.ConnectionError("failed https://api.example.com/search?app_key=SECRET")

    monkeypatch.setattr(s.s, "request", boom)
    with pytest.raises(rq.ConnectionError) as e:
        s.request("GET", "https://api.example.com/search", params={"app_key": "SECRET"})
    assert "SECRET" not in str(e.value)
