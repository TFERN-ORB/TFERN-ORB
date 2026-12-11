"""The matching engine (SPEC.md §1): evidence lines, AWS/GCP judgement, location, pay, contract.

Descriptions here are written in the style of real UK adverts (section headers, bullets, pay
lines). Real saved adverts are added as fixtures from phase 3 on (tests/test_real_adverts.py).
"""
import pytest

from devops_radar.filters import is_strong_match
from devops_radar.matching import evaluate, judge_location, lines_of, parse_pay, quote, seniority
from devops_radar.models import Job

AZURE_CORE = """About us
We run our whole estate on Microsoft Azure.
What you'll do
- Build and run our AKS clusters with Flux and Helm.
- Manage all infrastructure as code with Terraform.
- Look after Azure DevOps pipelines, Key Vault and Azure Monitor.
"""


def mk(desc=AZURE_CORE, title="Senior Platform Engineer", location="London", **kw):
    return Job(source="greenhouse", url="https://example.com/j/1", employer="Example Ltd",
               title=title, location_raw=location, description_text=desc, **kw)


def ev(cfg, **kw):
    return evaluate(mk(**kw), cfg)


# --- AKS ----------------------------------------------------------------------------------------
def test_aks_and_terraform_lines_are_quoted(cfg):
    j = ev(cfg)
    assert j.rejected_reason is None
    assert j.aks_evidence == "Build and run our AKS clusters with Flux and Helm."
    assert j.terraform_evidence == "Manage all infrastructure as code with Terraform."
    assert not j.aks_inferred and j.other_cloud_mentions == 0


@pytest.mark.parametrize("line", [
    "You will operate Azure Kubernetes Service at scale.",
    "Experience with Azure Kubernetes Services (AKS) is essential.",
    "Our platform (AKS, Terraform, ArgoCD) serves 2m users.",
])
def test_aks_wordings(cfg, line):
    j = ev(cfg, desc=f"{line}\nTerraform for everything.")
    assert j.aks_evidence and line.split()[0] in j.aks_evidence


@pytest.mark.parametrize("desc", [
    "She asks great questions. We use Terraform on Azure.",      # 'asks' is not AKS
    "Aks is our nickname. Terraform on Azure.",                   # not capitals
    "Kubernetes experience. Terraform. Azure.",                   # Azure named once only
])
def test_no_aks(cfg, desc):
    assert ev(cfg, desc=desc).rejected_reason == "no AKS in the description"


def test_aks_in_title_only_is_not_enough(cfg):
    """The brief: read from the description, not just the title."""
    j = ev(cfg, title="AKS Platform Engineer", desc="Terraform on Azure. Kubernetes.")
    assert j.rejected_reason == "no AKS in the description"


def test_kubernetes_on_azure_only_stack_is_inferred(cfg):
    desc = ("We are Azure-only: Azure SQL, Azure Front Door and Azure Monitor.\n"
            "Our services run on Kubernetes.\nTerraform modules for everything.")
    j = ev(cfg, desc=desc)
    assert j.rejected_reason is None and j.aks_inferred
    assert j.aks_evidence == "Our services run on Kubernetes."
    assert "AKS not named" in j.watch_outs
    assert not is_strong_match(j, cfg.criteria)


def test_kubernetes_with_any_aws_is_not_inferred(cfg):
    desc = ("Azure SQL, Azure Front Door, Azure Monitor and Azure Functions.\n"
            "Nice to have: AWS.\nKubernetes.\nTerraform.")
    assert ev(cfg, desc=desc).rejected_reason == "no AKS in the description"


def test_no_terraform(cfg):
    j = ev(cfg, desc="Run our AKS clusters. Infrastructure as code with Bicep.")
    assert j.rejected_reason == "no Terraform in the description"


def test_terraform_lowercase_and_cloud(cfg):
    assert ev(cfg, desc="AKS clusters. We use terraform cloud and Atlantis.").terraform_evidence


# --- AWS / GCP ------------------------------------------------------------------------------------
def test_nice_to_have_aws_allowed_on_azure_stack(cfg):
    """Tom, 2026-12-11: allowed if it looks predominantly Azure."""
    j = ev(cfg, desc=AZURE_CORE + "Nice to have: some AWS exposure.")
    assert j.rejected_reason is None and j.other_cloud_mentions == 1
    assert "Nice to have: some AWS exposure." in j.watch_outs
    assert not is_strong_match(j, cfg.criteria)   # alerts need no AWS/GCP at all


def test_desirable_section_counts_as_nice(cfg):
    desc = AZURE_CORE + "Desirable\n- Experience of GCP\n"
    j = ev(cfg, desc=desc)
    assert j.rejected_reason is None and j.other_cloud_mentions == 1


def test_two_mentions_need_three_times_as_much_azure(cfg):
    """5 Azure mentions vs 2 GCP is not 'predominantly Azure' at the 3:1 setting."""
    j = ev(cfg, desc=AZURE_CORE + "Desirable\n- Experience of GCP or BigQuery\n")
    assert j.rejected_reason.startswith("AWS/GCP is a main part of the stack")


@pytest.mark.parametrize("extra", [
    "Essential: strong experience with AWS (EKS, EC2, S3).",
    "Requirements\n- Hands-on AWS experience",
    "You will need production experience of Google Cloud.",
])
def test_required_aws_or_gcp_excluded(cfg, extra):
    assert ev(cfg, desc=AZURE_CORE + extra).rejected_reason.startswith("AWS/GCP required")


def test_azure_or_aws_alternative_is_not_a_requirement(cfg):
    j = ev(cfg, desc=AZURE_CORE + "Requirements\n- Strong Azure (or AWS) experience")
    assert j.rejected_reason is None and j.other_cloud_mentions == 1


@pytest.mark.parametrize("extra", [
    "We are a multi-cloud business.",
    "Our platform is cloud-agnostic.",
    "You'll work across AWS and Azure.",
])
def test_multi_cloud_excluded(cfg, extra):
    assert ev(cfg, desc=AZURE_CORE + extra).rejected_reason.startswith("multi-cloud role")


def test_aws_as_a_main_part_of_the_stack_excluded(cfg):
    desc = ("We run AKS and some services on EKS.\nTerraform for both clouds.\n"
            "Data lands in S3 and is processed by Lambda.")
    assert ev(cfg, desc=desc).rejected_reason.startswith("AWS/GCP is a main part of the stack")


def test_adjacent_terms_count_once_and_short_terms_need_capitals(cfg):
    j = ev(cfg, desc=AZURE_CORE + "Bonus: AWS Lambda.\nWe like weeks, eks and s3cret jokes.")
    assert j.other_cloud_mentions == 1


# --- location -------------------------------------------------------------------------------------
@pytest.mark.parametrize("loc,text,ok,pattern", [
    ("London", "Hybrid, 2 days a week in the office.", True, "hybrid"),
    ("London, England, United Kingdom", "Office-based in Shoreditch.", True, "onsite"),
    ("Remote (UK)", "", True, "remote"),
    ("Remote", "This is a fully remote role within the UK.", True, "remote"),
    ("United Kingdom", "Our London office is in King's Cross. Hybrid.", True, "hybrid"),
    ("London or Manchester", "", True, "unknown"),
    ("", "Based in our London office.", True, "unknown"),
    ("Manchester, Hybrid", "", False, None),
    ("Remote - EMEA", "", False, None),
    ("Remote, Europe", "Work from anywhere in Europe.", False, None),
    ("Sydney, New South Wales", "", False, None),
    ("Dublin, Ireland", "", False, None),
])
def test_location(loc, text, ok, pattern):
    p = judge_location(loc, text)
    assert p.ok is ok
    if ok and pattern != "unknown":
        assert p.pattern == pattern


def test_remote_emea_with_uk_named_is_allowed():
    assert judge_location("Remote - EMEA", "Remote within the UK; occasional travel.").ok


def test_vague_uk_location_kept_and_flagged(cfg):
    j = ev(cfg, location="United Kingdom")
    assert j.rejected_reason is None and "location only says UK" in j.watch_outs


def test_location_rejection_stored(cfg):
    assert ev(cfg, location="Leeds").rejected_reason.startswith("outside London")


# --- pay ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,expect", [
    ("Salary: £85,000 - £95,000 + benefits", (85000, 95000, "annual")),
    ("£85k–£95k plus bonus", (85000, 95000, "annual")),
    ("Up to £90k base", (90000, None, "annual")),
    ("£80k + bonus + equity", (80000, None, "annual")),
    ("Rate: £600 per day, outside IR35", (600, None, "daily")),
    ("£550-£650 a day", (550, 650, "daily")),
    ("£500/day inside IR35", (500, None, "daily")),
])
def test_parse_pay(text, expect):
    assert parse_pay(text)[:3] == expect


@pytest.mark.parametrize("text", [
    "We raised £20m funding last year.", "A £1,500 learning budget.", "£25 per hour",
    "Annual training budget of £2,000.", "We have a pension of £30,000 a year matched.",
])
def test_not_pay(text):
    assert parse_pay(text) is None


def test_pay_parsed_from_description_and_display(cfg):
    j = ev(cfg, desc=AZURE_CORE + "Salary £85,000 - £95,000.")
    assert (j.salary_min, j.salary_max, j.salary_stated) == (85000, 95000, True)
    j = ev(cfg, desc=AZURE_CORE + "Day rate £600 per day.", title="DevOps Engineer")
    assert j.salary_display == "£600/day" and j.employment == "contract" and j.rejected_reason is None


@pytest.mark.parametrize("title,pay,ok", [
    ("DevOps Engineer", "£60,000", False),             # mid level below £70k
    ("Senior DevOps Engineer", "£60,000", True),       # Senior+ at any pay (Tom, 2026-12-11)
    ("Lead Platform Engineer", "£400 per day", True),
    ("DevOps Engineer", "£400 per day", False),
    ("DevOps Engineer", "£65,000 - £75,000", True),    # the range reaches £70k
    ("DevOps Engineer", "£500 per day", True),
    ("Platform Engineer", "", True),                   # not stated: kept and flagged
])
def test_pay_rule(cfg, title, pay, ok):
    j = ev(cfg, title=title, desc=AZURE_CORE + (f"Salary {pay}." if pay else ""))
    assert (j.rejected_reason is None) is ok, j.rejected_reason
    if not pay:
        assert "salary not stated" in j.watch_outs


def test_range_starting_below_floor_is_a_watch_out(cfg):
    j = ev(cfg, title="DevOps Engineer", desc=AZURE_CORE + "Salary £65,000 - £75,000.")
    assert "range starts below the floor" in j.watch_outs


# --- level, contract type, agency ------------------------------------------------------------------
@pytest.mark.parametrize("title,level", [
    ("Senior DevOps Engineer", "senior"), ("Sr. Platform Engineer", "senior"),
    ("Lead SRE", "lead"), ("Principal Cloud Engineer", "principal"),
    ("Staff Platform Engineer", "staff"), ("Head of Platform Engineering", "head"),
    ("Platform Engineering Manager", "manager"), ("DevOps Engineer", "mid"),
    ("Cloud Engineer II", "mid"),
])
def test_seniority(title, level):
    assert seniority(title) == level


@pytest.mark.parametrize("title,extra,expect", [
    ("DevOps Engineer (Contract)", "", "contract"),
    ("DevOps Engineer", "6-month contract, outside IR35.", "contract"),
    ("DevOps Engineer", "12-month fixed term contract.", "ftc"),
    ("DevOps Engineer", "This is a permanent role.", "perm"),
    ("DevOps Engineer", "Salary £80,000.", "perm"),
    ("DevOps Engineer", "", "unknown"),
])
def test_employment(cfg, title, extra, expect):
    assert ev(cfg, title=title, desc=AZURE_CORE + extra).employment == expect


def test_both_perm_and_contract_allowed(cfg):
    for extra in ("This is a permanent role.", "6-month contract, outside IR35. £550 per day."):
        assert ev(cfg, desc=AZURE_CORE + extra).rejected_reason is None


def test_agency_phrase_in_description(cfg):
    j = ev(cfg, desc="My client is hiring. " + AZURE_CORE)
    assert j.employer_type == "recruitment_agency" and j.rejected_reason.startswith("agency phrase")


def test_title_rule_runs_first(cfg):
    assert ev(cfg, title="Junior DevOps Engineer").rejected_reason == "title: 'junior'"


# --- quoting and stability -------------------------------------------------------------------------
def test_long_line_is_quoted_around_the_match():
    line = ("word " * 80) + "we deploy everything to AKS today " + ("more " * 80)
    q = quote(line, line.index("AKS"), line.index("AKS") + 3)
    assert "AKS" in q and q.startswith("…") and q.endswith("…") and len(q) <= 245


def test_lines_split_on_bullets_and_sentences():
    assert lines_of("Intro. We run AKS.\n• Terraform • Helm") == ["Intro.", "We run AKS.", "Terraform", "Helm"]


def test_evaluate_is_idempotent(cfg):
    j = ev(cfg, desc=AZURE_CORE + "Salary £85,000. Nice to have: AWS.")
    once = j.model_dump()
    assert evaluate(j, cfg).model_dump() == once


def test_strong_match_end_to_end(cfg):
    j = ev(cfg, desc=AZURE_CORE + "Salary £85,000 - £95,000. Hybrid, 2 days a week in the office.")
    assert j.rejected_reason is None and is_strong_match(j, cfg.criteria) and j.fit_score >= 70


def test_rule_change_applies_to_stored_roles(seeded, cfg):
    """refresh_matches re-judges stored roles, so a config change reaches them."""
    from devops_radar.pipeline import refresh_matches

    assert refresh_matches(seeded, cfg) == 2
    cfg.criteria["terraform_terms"] = ["pulumi"]
    assert refresh_matches(seeded, cfg) == 0
    assert all(j.rejected_reason == "no Terraform in the description"
               for j in seeded.query("source = 'sample' AND employer_type = 'in_house'"))


# --- Tom's priorities and excluded employers (2026-12-11) ------------------------------------------
@pytest.mark.parametrize("employer,reason", [
    ("HSBC UK Bank plc", "large employer"), ("Lloyds Banking Group", "large employer"),
    ("Bloomberg L.P.", "large employer"), ("Tata Consultancy Services", "large consultancy"),
    ("HCLTech", "large consultancy"), ("Capgemini UK", "large consultancy"),
    ("Accenture", "large consultancy"), ("Deloitte LLP", "large consultancy"),
])
def test_excluded_employers(cfg, employer, reason):
    j = evaluate(Job(source="greenhouse", url="https://example.com/j/1", employer=employer,
                     title="Senior Platform Engineer", location_raw="London",
                     description_text=AZURE_CORE + "Salary £90,000."), cfg)
    assert j.rejected_reason and reason in j.rejected_reason


@pytest.mark.parametrize("employer", ["Lloyd's of London", "Marshmallow", "Citizens Advice", "Metaswitch"])
def test_exclusion_needs_a_whole_word_prefix(cfg, employer):
    j = evaluate(Job(source="greenhouse", url="https://example.com/j/1", employer=employer,
                     title="Senior Platform Engineer", location_raw="London",
                     description_text=AZURE_CORE + "Salary £90,000."), cfg)
    assert j.rejected_reason is None


def test_priorities_raise_the_fit_score(cfg):
    plain = ev(cfg, desc=AZURE_CORE + "Salary £85,000.")
    rich = ev(cfg, desc=AZURE_CORE + "We are a fast-growing payments platform. Salary £95,000 - £110,000.")
    assert plain.fit_reason is None
    assert rich.fit_reason == "Priority: £100k+, fintech/payments (from the advert)"
    assert rich.fit_score == plain.fit_score + 25


def test_priority_size_and_sector_from_target_brands(cfg):
    cfg.brands = cfg.brands + [{"name": "Tiny Pay", "ats": "unknown", "sector": "payments", "employees": 120}]
    if hasattr(cfg, "_brand_index"):
        del cfg._brand_index
    j = evaluate(Job(source="greenhouse", url="https://example.com/j/1", employer="Tiny Pay Ltd",
                     title="Senior Platform Engineer", location_raw="London",
                     description_text=AZURE_CORE + "Day rate £750."), cfg)
    assert j.fit_reason == "Priority: £100k+, fintech/payments, 10-1000 staff"
