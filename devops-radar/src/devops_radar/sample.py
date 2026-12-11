"""FICTIONAL sample jobs for dry-run demos and tests. Not real roles: employers are made up
so nobody mistakes them for real vacancies. Never written to the real DB."""
from __future__ import annotations

from datetime import date, timedelta

from devops_radar.models import Job

_STRONG = """About the role
You will run our customer-facing platform on Azure Kubernetes Service (AKS) across two regions.
What you'll do
- Build and maintain our AKS clusters, ingress and GitOps tooling (Flux).
- Write and review Terraform modules for all Azure infrastructure.
- Own Azure DevOps pipelines, Key Vault integration and Azure Monitor alerting.
What we offer
Hybrid working, 2 days a week in our London office. Salary £85,000 - £95,000."""

_CONTRACT = """6-month contract, outside IR35, £600 per day.
We are moving our services onto AKS and need an experienced engineer to lead the work.
Infrastructure is defined in Terraform and deployed with Azure Pipelines.
Remote within the UK, occasional visits to London."""

_MINOR_AWS = """Our stack is Azure end to end: AKS, Azure SQL, Service Bus, Entra ID and Bicep for legacy pieces.
You will be the main author of our Terraform codebase and look after our AKS clusters.
Nice to have: some exposure to AWS from a previous role.
Senior level, salary not disclosed. Hybrid, London (Shoreditch)."""

_INFERRED = """We are an Azure-only shop. Our services run on Kubernetes in Azure, with Azure Front Door,
Azure SQL and Azure Monitor. You will extend our Terraform and Helm charts.
London, hybrid (3 days in office). £72,000 + bonus."""


def sample_jobs(today: date) -> list[Job]:
    common = dict(source="sample", status="live", employer_type="in_house", is_london=True)
    return [
        Job(**common, title="[SAMPLE] Senior Platform Engineer (Azure)", employer="Example Payments Ltd",
            url="https://example.com/jobs/platform-1", location_raw="London (hybrid, 2 days)",
            work_pattern="hybrid", salary_min=85000, salary_max=95000, salary_stated=True,
            salary_period="annual", employment="perm", seniority="senior", sector="fintech",
            description_text=_STRONG, azure_mentions=6,
            aks_evidence="You will run our customer-facing platform on Azure Kubernetes Service (AKS) across two regions.",
            terraform_evidence="Write and review Terraform modules for all Azure infrastructure.",
            fit_score=95, watch_outs="Fictional sample job, for layout testing only.",
            closing_date=today + timedelta(days=12)),
        Job(**common, title="[SAMPLE] DevOps Engineer – AKS migration", employer="Example Retail Group",
            url="https://example.com/jobs/devops-2", location_raw="Remote (UK)", is_uk_remote=True,
            work_pattern="remote", salary_min=600 * 220, salary_stated=True, salary_period="daily",
            employment="contract", seniority="mid", sector="retail",
            description_text=_CONTRACT, azure_mentions=2,
            aks_evidence="We are moving our services onto AKS and need an experienced engineer to lead the work.",
            terraform_evidence="Infrastructure is defined in Terraform and deployed with Azure Pipelines.",
            fit_score=88, watch_outs="6-month contract; check IR35 wording in the contract itself."),
        Job(**common, title="[SAMPLE] Lead Site Reliability Engineer", employer="Example Media Co",
            url="https://example.com/jobs/sre-3", location_raw="London (Shoreditch)",
            work_pattern="hybrid", salary_stated=False, employment="perm", seniority="lead",
            sector="media", description_text=_MINOR_AWS, azure_mentions=6, other_cloud_mentions=1,
            other_cloud_evidence="Nice to have: some exposure to AWS from a previous role.",
            aks_evidence="You will be the main author of our Terraform codebase and look after our AKS clusters.",
            terraform_evidence="You will be the main author of our Terraform codebase and look after our AKS clusters.",
            fit_score=78, watch_outs="Salary not stated; AWS appears once as a nice-to-have."),
        Job(**common, title="[SAMPLE] Cloud Infrastructure Engineer", employer="Example Health Trust",
            url="https://example.com/jobs/cloud-4", location_raw="London", work_pattern="hybrid",
            salary_min=72000, salary_stated=True, salary_period="annual", employment="perm",
            seniority="mid", sector="health", description_text=_INFERRED, azure_mentions=5,
            aks_evidence="Our services run on Kubernetes in Azure, with Azure Front Door,", aks_inferred=True,
            terraform_evidence="You will extend our Terraform and Helm charts.",
            fit_score=70, watch_outs="AKS is not named; Kubernetes in an Azure-only stack."),
        Job(source="sample", status="live", employer_type="recruitment_agency", is_london=True,
            title="[SAMPLE] Platform Engineer", employer="Example Cloud Recruiters",
            url="https://example.com/jobs/agency-5", location_raw="London", work_pattern="hybrid",
            salary_min=80000, salary_stated=True, salary_period="annual",
            description_text="We are recruiting on behalf of our client, a fintech running AKS "
                             "and Terraform on Azure. London, hybrid. £80,000.",
            rejected_reason="agency phrase: 'on behalf of our client'"),
    ]
