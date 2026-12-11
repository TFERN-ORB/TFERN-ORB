# DevOps Job Radar: working notes for Claude

A separate tool from `../rachel-job-radar/`, built the same way (copied, not imported). Full
brief: `SPEC.md`. This file repeats the rules (spec §1) and the build plan (spec §9).
**Never change anything in `rachel-job-radar/` from this project.**

## Rules (spec §1; Tom's answers of 2026-12-11)

**Roles:** DevOps Engineer, Platform Engineer, Site Reliability Engineer, Cloud Engineer,
Infrastructure Engineer, Kubernetes Engineer, Cloud Platform/Infrastructure Lead. All levels,
subject to the pay rule (juniors/graduates/interns are dropped: they can't meet it).

**Must have both, read from the description (not the title):**
- **AKS**: "AKS" (whole word, capitals) or "Azure Kubernetes Service". Plain "Kubernetes" only
  counts when the role is clearly Azure-only (no AWS/GCP term at all); it is then marked
  *AKS inferred* and is never a strong match.
- **Terraform.**

**Exclude:**
- AWS or GCP required or a main part of the stack (EKS, GKE, EC2, S3, Lambda, CloudFormation,
  BigQuery…). Multi-cloud roles are out. A passing mention is **allowed** if the stack is
  predominantly Azure (few AWS/GCP mentions, Azure terms far outnumber them; thresholds in
  `config/criteria.yaml`). The allowed mention is quoted as a watch-out.
- Location: only London (on-site or hybrid) or remote within the UK. "Remote EMEA/Europe" is
  out unless the UK is named.
- Recruitment-agency postings (blocklist + phrases like "on behalf of our client"). In-house only.
- Employers Tom doesn't want to see (Tom, 2026-12-11): giants ("HSBC, Lloyds, Bloomberg"),
  Indian consultancies ("TCS, HCL") and big consultancies ("Capgemini, Accenture, Deloitte").
  List in `config/excluded_employers.yaml` (giant = roughly 10,000+ staff); rejected from every
  source. Firms of 1,000-10,000 are not excluded, only not prioritised.

**Priorities** (Tom, 2026-12-11; `priority` in `config/criteria.yaml`): **£100k+** (or £700/day),
**fintech / payments**, companies of **10-1000 staff**. They reject nothing: each one met adds
points to the fit score, so these roles come first in the digest, and the card says which
were met ("Priority: £100k+, fintech/payments"). Sector and size come from the employer's
target_brands.yaml entry (`sector`, approximate `employees`); for other sources, fintech/payments
is read from the advert's wording. Strong match (instant alert) is unchanged by priorities.

**Contract type:** both perm and contract (FTC too).
**Pay:** Senior or above (senior, lead, principal, staff, head, manager) at any pay; otherwise
stated pay must reach **£70k** a year or **£500/day** (top of a range counts). No salary stated
→ kept and flagged "salary not stated".
**Evidence:** every result quotes the line naming AKS and the line naming Terraform.
**Live:** each role is confirmed open on its own page before sending. Each role is sent once.

**AWS/GCP judgement** (`matching.judge_clouds`): out if multi-cloud wording, or an AWS/GCP line
reads as a requirement (in the line or under a Requirements/Essential header, unless it is in a
nice-to-have line/section or an "Azure or AWS" alternative), or more than 2 mentions, or Azure
mentions under 3x the AWS/GCP ones. Adjacent terms ("AWS Lambda") count once.

**Strong match** (instant alert): every rule above, AKS named (not inferred), no AWS/GCP
mention at all, pay stated and at/above the floor, in-house.

**Outputs:** daily 07:00 UK collect + strong-match alerts; weekly digest **Tuesday 08:00 UK**,
strong matches first. Own plain look, no emoji. Recipient and admin addresses live in `.env`
/ GitHub secrets only (`RECIPIENT_EMAIL`, `ADMIN_EMAIL`): this repo is public, so no address
is committed. Own go-live switch `DEVOPS_RADAR_GO_LIVE` (Rachel's `RADAR_GO_LIVE` never applies).

## Build phases (do in order; after each: pytest + dry run, commit, push to claude/devops-radar)

1. ✅ Skeleton: copy + rename to `devops_radar`, DevOps job model and schema, config, CLI,
   clock (07:00 daily / Tue 08:00 digest), plain templates, sample jobs, `--dry-run`.
2. ✅ Matching engine (`matching.py`): AKS / Terraform evidence lines, AWS/GCP judgement, location,
   seniority, pay parsing (£k, ranges, day rates), perm/contract, agency, watch-out, fit score.
   `pipeline.refresh_matches` re-judges every non-closed role each run. Tested on adverts
   written in the style of real ones (tests/test_matching.py); real saved adverts come with
   phase 3 (this session's network blocked the ATS APIs, 2026-12-11).
3. ✅ Target employers: fintech/payments-first UK list (rebuilt for the priorities, 2026-12-11),
   `discover` + `ats-detect`: 56 of 122 connected (`docs/phase3-coverage-2026-12-11.md`). First real
   dry run: 24 roles in the family, 2 qualify (Ensono). Real adverts pinned in
   `tests/test_real_adverts.py`. Workday boards answer 429 from the cloud session (as in Rachel's radar).
   **Open question for Tom:** the fintech/payments employers' platform roles are almost all AWS/GCP
   and none named AKS on 2026-12-11; ask whether AKS stays a hard requirement for them.
4. X-ray search with this radar's own budget (see below).
5. Reed + Adzuna with DevOps fixtures (skipped with a warning if keys are missing).
6. Liveness checker (fetch each role's own page) + sent record.
7. Email polish; `devops-radar test-email` to ADMIN_EMAIL.
8. After Tom approves the test and says "go live": GitHub Actions schedule (repo-root
   `.github/workflows/`, `working-directory: devops-radar`), timezone guard, DB committed back.

## Working agreement
- **All email stays `--dry-run` until Tom says "go live".** Send him a test first.
- Set up the schedule only after Tom has approved the test email.
- Never scrape LinkedIn or Indeed. Respect robots.txt, ~1 request/second per domain, honest
  User-Agent (`DevOpsJobRadar/0.1`).
- One failing source must never kill a run: catch, log to `runs`, carry on.
- Never commit secrets; keys go in `params=`/`auth=`, never in a URL string.
- Tests never touch the network (`tests/conftest.py` blocks sockets). Save real responses as
  fixtures. The ATS fixtures copied from Rachel's radar hold account-manager roles; reader tests
  parse them with `conftest.RECORDED_FAMILY`.

## SerpApi budget (shared key)
`SERPAPI_KEY` is shared with Rachel's radar (free plan, 250 searches/month). This radar:
- spends at most **40 searches a month** (`search_xray.monthly_budget`), counted in its own DB;
- never searches when the account has 15 + margin or fewer left (Rachel's reserve is 15);
- a dry run still spends searches.
Rachel's radar paces itself on what the account has left, so every search here slightly
shrinks her daily share; keep this budget small.

## Layout notes
- Lives in `devops-radar/` of the `tfern-orb` repo. Package `devops_radar`, command
  `devops-radar` (so it can sit in the same Python env as Rachel's `radar`).
- `data/radar.db` is committed on purpose (root `.gitignore` ignores `data/`; the local one
  re-includes it).
- Run: `pip install -e .[dev]`, then `devops-radar --help`; tests: `pytest` from this folder.
