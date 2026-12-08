# Rachel Job Radar — working notes for Claude

Full brief: `SPEC.md`. This file repeats the rules (spec §1) and the build plan (spec §9).

## Rules (spec §1)

**Relevant role:** client services, account management, client/customer success,
partnerships / partner management, member or partner relations.
**Location:** London, or remote within the UK (hybrid London fine).
**Pay:** base ≥ £52,000. No salary stated → keep only if level + employer make £52k+
likely, and flag `salary_unknown`.
**Live:** still accepting applications.

**Hard exclusions**
- Sales: quota, new business, business development, hunter, commission/OTE-led, SDR/BDR,
  Account Executive (sales sense), main KPI = new revenue.
- Recruitment-agency postings (blocklist + phrases like "on behalf of our client", "my client").
- Agencies as employers (design, creative, PR, media, marketing, experiential) — unless
  sports- or fashion-focused.
- Banks, law firms, insurers.

**Perfect match** (instant alert) — all of:
1. passes every hard rule; 2. base ≥ £60,000 *stated*; 3. hybrid;
4. sector ∈ fashion, fitness_sport, education, womens_health; 5. in-house employer;
6. LLM fit score ≥ 85 and `is_sales = false` at high confidence.

**Outputs:** daily 18:00 UK scrape/score/store + instant perfect-match alerts;
Friday 12:00 UK digest (★ first), each role sent once. Recipient
`rachelbostock19@gmail.com`; optional BCC Tom.

## Build phases (spec §9) — do in order

1. ✅ Skeleton: repo, config files, SQLite store, Job model, CLI, `--dry-run`.
2. ✅ ATS sources: Greenhouse, Lever, Ashby + brand discovery (`radar discover`).
3. Workday and SmartRecruiters.
4. Job-board APIs: Adzuna, Reed (+ agency filter).
5. X-ray search source.
6. Sector feeds.
7. Normalise, dedupe, rule filter (+ unit tests).
8. LLM classifier (prompt, JSON validation, caching, golden set).
9. Liveness checker.
10. Emails via Gmail API or Resend (test to Tom first).
11. GitHub Actions (daily + Friday, timezone guard, commit DB back).
12. Monitoring: run reports, failure emails.
13. Optional: Google Sheet mirror, feedback loop.

## Working agreement
- After each phase: run tests (`pytest` from this folder) and show a dry-run before moving on.
- **All email stays `--dry-run` until Tom says "go live".** Dry-run writes `out/*.html`.
- Never scrape LinkedIn or Indeed directly. Official APIs/RSS first; ~1 req/s per domain;
  clear User-Agent; respect robots.txt.
- One failing source must never kill a run — catch, log to `runs`, carry on.
- Ask for API keys only when a phase needs them. Never commit secrets.

## Layout notes
- This project lives in the `rachel-job-radar/` subfolder of the `tfern-orb` repo (the root
  holds an unrelated project). GitHub only reads workflows from the repo root, so phase 11
  puts them in `/.github/workflows/` with `working-directory: rachel-job-radar`.
- `data/radar.db` is committed on purpose (the root `.gitignore` ignores `data/`; the local
  `.gitignore` re-includes it).
- Run: `pip install -e .[dev]` then `radar --help` (or `python -m radar`).

## Dev environment
- This session's cloud environment is "tfern-orb" (personal). Its network allows only the job
  APIs: boards-api(.eu).greenhouse.io, api(.eu).lever.co, api.ashbyhq.com,
  api.smartrecruiters.com, apply.workable.com. Later phases need more hosts (Adzuna, Reed,
  search API, Anthropic, email). GitHub Actions has open network, so only dev is affected.
- Tests must never touch the network: `tests/conftest.py` blocks sockets and empties the
  source registry. Use saved fixtures in `tests/fixtures/`.
