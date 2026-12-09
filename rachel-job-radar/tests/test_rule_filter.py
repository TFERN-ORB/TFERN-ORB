"""Title and qualification rules (Tom, 2026-12-09): delivery/project roles are in scope,
but not technical ones or ones asking for PRINCE2-type qualifications."""
import pytest

from radar.filters import rule_reason
from radar.models import Job
from radar.sources.common import title_in_family


def job(title, desc=""):
    return Job(source="adzuna", url="u", employer="Acme", title=title, description_text=desc)


@pytest.mark.parametrize("title", [
    "Client Delivery Manager", "Delivery Manager", "Senior Project Manager",
    "Marketing Project Manager", "Creative Project Manager", "Delivery Lead – Brand Campaigns",
])
def test_delivery_and_project_titles_collected_and_pass(cfg, title):
    assert title_in_family(title, cfg.criteria["title_family"])
    assert rule_reason(job(title, "Run campaigns for our hospitality clients."), cfg.criteria) is None


@pytest.mark.parametrize("title,why", [
    ("IT Project Manager", "too technical"),
    ("Technical Delivery Manager", "too technical"),
    ("Software Delivery Lead", "too technical"),
    ("Construction Project Manager", "too technical"),
    ("Project Manager - Fit-Out", "too technical"),
    ("Data Delivery Manager", "too technical"),
    ("Technical Account Manager", "too technical"),
    ("Clinical Project Manager", "too technical"),
    ("Sales Account Manager", "title"),
    ("Business Development Manager", "title"),
])
def test_technical_and_sales_titles_rejected(cfg, title, why):
    assert rule_reason(job(title), cfg.criteria).startswith(why)


@pytest.mark.parametrize("desc", [
    "Requirements: PRINCE2 Practitioner or equivalent.",
    "You will hold a PMP or APM PMQ certification.",
    "Prince 2 Foundation is essential.",
    "Nice to have: PRINCE2®.",
])
def test_pm_qualifications_rejected(cfg, desc):
    assert "PM qualification" in rule_reason(job("Project Manager", desc), cfg.criteria)


def test_no_false_positives(cfg):
    ok = [
        ("Wholesale Account Manager", ""),                  # "sales" only as a whole word
        ("Project Manager", "Edit our website and digital content for retail clients."),
        ("Client Services Manager", "Lead the account team. Agile ways of working."),
        ("Partnerships Manager", "Make it count."),          # 'it' only matters in the title
    ]
    for title, desc in ok:
        assert rule_reason(job(title, desc), cfg.criteria) is None, title
