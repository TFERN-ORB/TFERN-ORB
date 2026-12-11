"""Cheap title rules (SPEC.md §5.4)."""
import pytest

from devops_radar.filters import rule_reason
from devops_radar.models import Job
from devops_radar.sources.common import title_in_family


def job(title):
    return Job(source="greenhouse", url="u", employer="Example", title=title)


@pytest.mark.parametrize("title", [
    "Senior DevOps Engineer", "Platform Engineer", "Site Reliability Engineer", "Cloud Engineer",
    "Infrastructure Engineer", "Kubernetes Engineer", "Cloud Platform Lead", "Principal SRE",
    "Azure DevOps Engineer (Contract)", "DevOps Engineer – AKS",
])
def test_family_titles_collected_and_pass(cfg, title):
    assert title_in_family(title, cfg.criteria["title_family"])
    assert rule_reason(job(title), cfg.criteria) is None


@pytest.mark.parametrize("title,word", [
    ("Junior DevOps Engineer", "junior"), ("Graduate Cloud Engineer", "graduate"),
    ("DevOps Apprentice", "apprentice"), ("Platform Engineering Intern", "intern"),
    ("Cloud Pre-Sales Engineer", "sales"), ("Data Platform Engineer", "data platform engineer"),
])
def test_excluded_titles(cfg, title, word):
    assert rule_reason(job(title), cfg.criteria) == f"title: '{word}'"
