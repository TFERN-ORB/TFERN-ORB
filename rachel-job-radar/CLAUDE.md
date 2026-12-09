# Rachel Job Radar — working notes for Claude

Full brief: `SPEC.md`. This file repeats the rules (spec §1) and the build plan (spec §9).

## Rules (spec §1)

**Relevant role:** client services, account management, client/customer success,
partnerships / partner management, member or partner relations; also delivery / project
manager roles in her area (no PRINCE2-type qualifications, nothing technical or specialist).
**Location:** London, or remote within the UK (hybrid London fine).
**Pay:** base ≥ £52,000. No salary stated → keep only if level + employer make £52k+
likely, and flag `salary_unknown`.
**Live:** still accepting applications.

**Hard exclusions**
- Sales: quota, new business, business development, hunter, commission/OTE-led, SDR/BDR,
  Account Executive (sales sense), main KPI = new revenue.
- Recruitment-agency postings (blocklist + phrases like "on behalf of our client", "my client").
- Agencies as employers (design, creative, PR, media, marketing, experiential) — unless
  sports-, fashion- or consumer/lifestyle-focused (hospitality, food and drink, travel,
  entertainment; Tom, 2026-12-09). Corporate/B2B agencies stay out.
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
3. ✅ Workday and SmartRecruiters, plus Workable, Teamtailor, Personio, Recruitee,
   SuccessFactors (partial feed) and Oracle readers. 62/139 brands wired up (14 added from
   `radar ats-detect`, 2026-12-09).
4. ✅ Job-board APIs: Adzuna, Reed (+ agency filter). Built and tested on SYNTHETIC fixtures;
   not yet run live (no keys in dev). Replace the *_synthetic.json fixtures with real responses.
5. ✅ X-ray search source (SerpApi Google, free plan 250/month): `site:<ATS domain>` + title
   terms + London; each hit's whole board is read with the existing reader. Budget-paced
   from SerpApi's free account endpoint; boards found are re-read free for 45 days.
6. ✅ Sector feeds: Escape the City, jobs.ac.uk, Global Sports Jobs (sitemap/listing ->
   job page only for role-family titles; known URLs skipped). Boards left out, and why,
   are listed at the top of `sources/sector_feeds.py`.
7. Normalise, dedupe, rule filter (+ unit tests). Started: `filters.rule_reason` (title
   exclusions, too-technical titles, PM qualifications) runs on every job in `collect`.
8. LLM classifier (prompt, JSON validation, caching, golden set).
9. Liveness checker.
10. ✅ Emails via Gmail API (refresh token, gmail.send) or Resend (`emailer.live_sender`).
    `radar test-email` sends a sample digest to ADMIN_EMAIL only. Anything to Rachel also
    needs RADAR_GO_LIVE=1, set only after Tom says "go live". An empty digest is never sent.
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
- Cloud environment "tfern-orb" (personal). Its network was created limited to the job APIs and
  has since been set to unrestricted by Tom. GitHub Actions has open network anyway.
- Tests must never touch the network: `tests/conftest.py` blocks sockets and empties the
  source registry. Use saved fixtures in `tests/fixtures/`.

## Sources notes
- Every reader in `src/radar/sources/` offers fetch/to_job and optionally list_fields (cheap
  pre-check) and detail (extra call only for kept jobs). `brands.FETCHERS` maps ats -> reader.
- A reader marked `PARTIAL = True` (SuccessFactors) never closes jobs for being absent.
- Where the unresolved brands are is noted at the top of `config/target_brands.yaml`.
  Jubel posts on Welcome to the Jungle / Escape the City. Escape the City is read (phase 6);
  Welcome to the Jungle blocks search in robots.txt and answers 403, so it is not.
- `radar ats-detect` (src/radar/ats_detect.py) fingerprints the job system behind each brand
  without a reader, from careers URLs in `config/careers_urls.yaml` (46 by hand, 45 via one
  SerpApi search each with `--lookup N`, which respects the X-ray reserve). It checks robots.txt
  for every host, follows redirects/iframes/"search jobs" links one level (homepages get one hop
  to Careers first), and writes `out/ats-coverage-<date>.{csv,md,json}`. Read-only: it changes
  no brand settings and spends no searches unless `--lookup` is given.
- Escape the City pay is stored as `salary_text` only; phase 7 parses it into numbers.
- Secrets: never put a key in a URL string. Pass it via `params=`/`auth=`: PoliteSession error
  messages drop the query string, because errors are saved to the committed runs table.
- Keys: REED_API_KEY (basic auth username), ADZUNA_APP_ID + ADZUNA_APP_KEY (query params),
  SERPAPI_KEY (query param `api_key`). A source whose keys are missing is skipped with a
  warning, not an error.
- X-ray (`sources/search_xray.py`): searches are a scarce budget (250/month, plan renews on
  the account's date, shared by every run that uses the key, local and Actions). The daily share
  is (left - reserve) / days to renewal, minus searches already made that London day, so
  forced re-runs spend nothing extra. `--dry-run` only stops email: a dry run still spends
  searches. Every search is logged in `xray_searches`; found boards in `xray_boards`.
  Google drops `site:` with bracketed ORs + past-week filter, or with 4 long terms: keep bare
  ORs, ~3 terms per group, qdr:m. Rachel's current role is in `docs/current_role.md`.
