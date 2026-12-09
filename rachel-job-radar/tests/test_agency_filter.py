import pytest

from radar.filters import agency_reason, apply_agency_filter
from radar.models import Job


def job(employer, desc="", title="Account Manager"):
    return Job(source="adzuna", url="u", employer=employer, title=title, description_text=desc)


@pytest.mark.parametrize("employer,expect", [
    ("Hays", "recruitment_agency"), ("Hays Specialist Recruitment", "recruitment_agency"),
    ("Michael Page", "recruitment_agency"), ("Robert Walters plc", "recruitment_agency"),
    ("Hays Travel", None), ("Strava", None), ("Pageant Media", None),
])
def test_agency_names(cfg, employer, expect):
    assert agency_reason(job(employer), cfg.blocklist)[0] == expect


def test_agency_phrases(cfg):
    assert agency_reason(job("Acme Talent Ltd", "We are recruiting on behalf of our client, a leading brand."), cfg.blocklist)[0] == "recruitment_agency"
    assert agency_reason(job("Peppy", "You'll look after our partners and member organisations."), cfg.blocklist)[0] is None


def test_creative_agency_unless_sport_or_fashion(cfg):
    assert agency_reason(job("Bold Studio", "We are an award-winning creative agency in Shoreditch."), cfg.blocklist)[0] == "creative_agency"
    assert agency_reason(job("Pitch Side", "We are a creative agency working only with sports brands and athletes."), cfg.blocklist)[0] is None


def test_apply_sets_rejection(cfg):
    j = apply_agency_filter(job("Michael Page"), cfg.blocklist)
    assert j.employer_type == "recruitment_agency" and "Michael Page" in j.rejected_reason


def test_consumer_lifestyle_agencies_allowed(cfg):
    """Tom, 2026-12-09: hospitality / food and drink / travel / entertainment agencies are allowed."""
    from radar.filters import agency_reason

    ok = job("Screen Pilot", "We're an award-winning digital marketing agency. We live and breathe "
                             "hospitality! Campaigns for hotel heavyweights and restaurant brands.")
    assert agency_reason(ok, cfg.blocklist)[0] is None
    assert agency_reason(job("Playtime", "An entertainment marketing agency for film and TV."), cfg.blocklist)[0] is None
    # corporate/B2B agencies stay out, even if staff travel to clients
    corp = job("Report Co", "A communications agency specialising in annual reports and sustainability "
                            "reporting. Occasional travel to client offices.")
    assert agency_reason(corp, cfg.blocklist)[0] == "creative_agency"
