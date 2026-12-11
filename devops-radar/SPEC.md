DevOps Job Radar — Build Spec

A background job radar for London / UK-remote DevOps-family roles on an Azure stack with AKS and
Terraform. It collects every day, and sends a weekly digest on Tuesdays at 08:00 UK, with an
instant alert for a strong match. Built the same way as `../rachel-job-radar/` (sources, store,
emailer, CLI copied, not imported).

---

## 1. Goals and rules

### Relevant role
- **Family:** DevOps Engineer, Platform Engineer, Site Reliability Engineer, Cloud Engineer,
  Infrastructure Engineer, Kubernetes Engineer, Cloud Platform / Infrastructure Lead. All levels
  (subject to pay; junior, graduate, intern, apprentice titles are dropped).
- **Stack, read from the description:** must name **AKS** ("AKS" or "Azure Kubernetes Service")
  **and Terraform**. Plain "Kubernetes" counts only when the role is clearly Azure-only; it is
  marked *AKS inferred*.
- **No AWS / GCP as a main part of the stack** (EKS, GKE, EC2, S3, Lambda, CloudFormation,
  BigQuery, Cloud Run…). Multi-cloud is out. A passing mention (e.g. "nice to have: AWS") is
  allowed when the stack is predominantly Azure (Tom, 2026-12-11).
- **Location:** London (on-site or hybrid) or remote within the UK. Remote EMEA/Europe only if
  the UK is named.
- **Employer:** in-house only; recruitment-agency postings are out.
- **Contract:** perm and contract (and FTC) all allowed.
- **Pay:** Senior or above at any pay; otherwise ≥ £70k a year or ≥ £500/day stated. No salary
  stated → kept and flagged.
- **Live:** still open on its own page.

### Evidence
Every result quotes the description line that names AKS and the line that names Terraform. An
allowed AWS/GCP mention is quoted as a watch-out.

### Strong match (instant alert)
All rules pass; AKS named (not inferred); no AWS/GCP mention; pay stated and at/above the floor;
in-house.

### Outputs
- **Daily 07:00 UK:** collect, filter, store; instant alert for new strong matches.
- **Tuesday 08:00 UK:** digest of every unsent, live, qualifying role, strong matches first.
  Each role is sent once. Never send an empty digest.
- **Each role shows:** title, employer, location & pattern, pay, perm/contract, AKS line,
  Terraform line, one-line watch-out, link to the role's own page.
- **Addresses** in `.env` / secrets only. Dry run until Tom says "go live"; test email first.

---

## 2. Architecture

```
GitHub Actions (cron) ─► devops_radar ─► Sources: target employers' ATS boards, X-ray search
                              │          (SerpApi -> whole boards), Reed, Adzuna
                              ├─► Rule filter (title, agency) ─► Matching engine (description)
                              ├─► Liveness checker (each role's own page)
                              ├─► Store (SQLite, data/radar.db, committed back)
                              └─► Email (Gmail API or Resend)
```
Timezone: cron fires at both candidate UTC hours; `clock.py` keeps the one that is 07:00 /
Tuesday 08:00 in London.

## 4. Data model
As in Rachel's radar (`jobs`, `runs`, `seen_urls`, `xray_searches`, `xray_boards`) with the
DevOps fields: `seniority`, `employment` (perm/contract/ftc/unknown), `aks_evidence`,
`aks_inferred`, `terraform_evidence`, `azure_mentions`, `other_cloud_mentions`,
`other_cloud_evidence`, `fit_score` (rule-based, ordering only), `watch_outs`,
`is_strong_match`, `live_note`.

## 5. Pipeline
1. **Collect**: target employers' boards; X-ray hits' whole boards; Reed/Adzuna. Title family
   and UK location are checked cheaply before any detail call.
2. **Rule filter**: title exclusions, agency names and phrases.
3. **Match** (`matching.py`): AKS/Terraform evidence, AWS/GCP judgement, location and pattern,
   seniority, pay and contract type, watch-out, fit score. Re-run over stored live roles every
   run, so a rule change applies to everything.
4. **Liveness**: fetch the role's own page; 404/410, redirect to a generic careers page, or
   "no longer accepting" wording → closed. Re-checked before every digest.
5. **Alert / digest**: as §1.

## 8. Ops, secrets, safety
Secrets: `SERPAPI_KEY` (shared with Rachel's radar), `REED_API_KEY`, `ADZUNA_APP_ID`,
`ADZUNA_APP_KEY`, Gmail (`GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`) or
`RESEND_API_KEY` + `EMAIL_FROM`, `RECIPIENT_EMAIL`, `ADMIN_EMAIL`, `DEVOPS_RADAR_GO_LIVE`.
Never scrape LinkedIn or Indeed; robots.txt; ~1 req/s per domain; honest User-Agent.
X-ray budget: 40 searches/month of its own; never below Rachel's 15-search reserve.

## 9. Build phases
See `CLAUDE.md`.
