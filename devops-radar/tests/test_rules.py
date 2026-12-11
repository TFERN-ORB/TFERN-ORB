"""Strong-match rule (SPEC.md §1) and the pay floor."""
import pytest

from devops_radar.filters import is_strong_match, meets_pay_floor, strong_match_failures
from devops_radar.models import Job

BASE = dict(source="greenhouse", url="u", employer="Example", title="Senior Platform Engineer",
            employer_type="in_house", aks_evidence="We run AKS.", terraform_evidence="Terraform.",
            salary_stated=True, salary_min=80000, salary_max=90000, salary_period="annual")


def test_strong(cfg):
    assert is_strong_match(Job(**BASE), cfg.criteria)


@pytest.mark.parametrize("change,why", [
    ({"aks_inferred": True}, "AKS inferred, not named"),
    ({"aks_evidence": None}, "no AKS evidence"),
    ({"terraform_evidence": None}, "no Terraform evidence"),
    ({"other_cloud_mentions": 1}, "mentions AWS/GCP"),
    ({"salary_stated": False, "salary_min": None, "salary_max": None}, "salary not stated"),
    ({"salary_min": 60000, "salary_max": 65000}, "pay below the floor"),
    ({"employer_type": "recruitment_agency"}, "agency"),
])
def test_not_strong(cfg, change, why):
    assert why in strong_match_failures(Job(**{**BASE, **change}), cfg.criteria)


@pytest.mark.parametrize("lo,hi,period,ok", [
    (70000, None, "annual", True), (65000, 75000, "annual", True),   # top of range reaches £70k
    (60000, 69000, "annual", False),
    (500 * 220, None, "daily", True), (450 * 220, 550 * 220, "daily", True),
    (450 * 220, None, "daily", False),
])
def test_pay_floor(cfg, lo, hi, period, ok):
    j = Job(**{**BASE, "salary_min": lo, "salary_max": hi, "salary_period": period})
    assert meets_pay_floor(j, cfg.criteria) is ok
