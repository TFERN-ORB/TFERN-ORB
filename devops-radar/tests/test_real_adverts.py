"""Real adverts saved from the target boards on 2026-12-11 (phase 3): the matching engine's
verdicts on them are pinned here. Descriptions are kept as the boards served them."""
import json
from pathlib import Path

import pytest

from devops_radar.filters import is_strong_match
from devops_radar.matching import evaluate
from devops_radar.models import Job

ADVERTS = json.loads((Path(__file__).parent / "fixtures" / "real_adverts_2026-12-11.json").read_text())


def job(a):
    return Job(source=a["source"], url=a["url"], employer=a["employer"], sector=a["sector"] or "unknown",
               title=a["title"], location_raw=a["location_raw"] or "", salary_text=a["salary_text"],
               description_text=a["description_text"])


@pytest.mark.parametrize("a", ADVERTS, ids=[f"{a['employer']}: {a['title']}" for a in ADVERTS])
def test_verdict(cfg, a):
    j = evaluate(job(a), cfg)
    if a["expected"] == "qualifies":
        assert j.rejected_reason is None
        assert "Azure Kubernetes Service" in j.aks_evidence and "Terraform" in j.terraform_evidence
        assert not is_strong_match(j, cfg.criteria)        # no salary stated
    else:
        assert j.rejected_reason and j.rejected_reason.startswith(
            {"multi-cloud": "multi-cloud", "no AKS": "no AKS"}[a["expected"]])


def test_gocardless_meets_every_priority_but_has_no_aks(cfg):
    a = next(a for a in ADVERTS if a["employer"] == "GoCardless")
    j = evaluate(job(a), cfg)
    assert j.rejected_reason == "no AKS in the description"
    assert j.fit_reason == "Priority: £100k+, fintech/payments, 10-1000 staff"
