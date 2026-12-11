import pytest

from devops_radar.filters import agency_reason, apply_agency_filter
from devops_radar.models import Job


def job(employer, desc="", title="Platform Engineer"):
    return Job(source="adzuna", url="u", employer=employer, title=title, description_text=desc)


@pytest.mark.parametrize("employer,expect", [
    # named in the brief
    ("Hays", "recruitment_agency"), ("Hays Specialist Recruitment", "recruitment_agency"),
    ("Harvey Nash", "recruitment_agency"), ("Hamilton Barnes", "recruitment_agency"),
    # Azure / Microsoft-stack specialists
    ("Nigel Frank International", "recruitment_agency"), ("Jefferson Frank", "recruitment_agency"),
    ("Computer Futures", "recruitment_agency"), ("La Fosse", "recruitment_agency"),
    ("Understanding Recruitment", "recruitment_agency"), ("Lorien", "recruitment_agency"),
    # in-house employers that share a first word with an agency stay in
    ("Hays Travel", None), ("Salt Bank", None), ("Opus Energy", None), ("Example Payments Ltd", None),
])
def test_agency_names(cfg, employer, expect):
    assert agency_reason(job(employer), cfg.blocklist)[0] == expect


@pytest.mark.parametrize("desc", [
    "We are recruiting on behalf of our client, a fast-growing fintech.",
    "My client is looking for a Senior Platform Engineer with AKS and Terraform.",
    "Our client, a leading retailer, is migrating to Azure.",
    "Acme Tech is acting as an employment agency in relation to this vacancy.",
])
def test_agency_phrases(cfg, desc):
    assert agency_reason(job("Acme Tech Talent", desc), cfg.blocklist)[0] == "recruitment_agency"


def test_in_house_wording_is_not_an_agency(cfg):
    desc = "You'll partner with our product teams and our clients' engineers to run AKS."
    assert agency_reason(job("Example Payments Ltd", desc), cfg.blocklist)[0] is None


def test_apply_sets_rejection(cfg):
    j = apply_agency_filter(job("Harvey Nash"), cfg.blocklist)
    assert j.employer_type == "recruitment_agency" and "Harvey Nash" in j.rejected_reason
