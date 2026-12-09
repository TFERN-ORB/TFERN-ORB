Rachel Job Radar — Build Spec for Claude Code

A background job-hunting service that runs every day at 18:00 UK time. It finds new client services and account management roles, including older roles it missed before, and stores them. It sends Rachel a curated digest every Friday at 12:00, and emails her straight away when it finds a "perfect match".

---

## 1. Goals and rules

### What counts as a relevant role
- **Role family:** client services, account management, client success / customer success, partnerships or partner management, and member or partner relations.
- **Example titles:** Client Services Manager, Account Manager, Senior Account Manager, Account Director, Client Partner, Client Success Manager, Partnerships Manager, Partner Manager, Relationship Manager, Member Relations Manager.
- **Location:** London, or remote within the UK. Hybrid in London is fine.
- **Pay:** base salary of £52,000 or more. If no salary is stated, keep the role only if the level and employer make £52k+ likely, and flag it as `salary_unknown`.
- **Live:** the role must still be accepting applications (see 5.6).

### Hard exclusions
- **Sales jobs:** quota-carrying, new business, "business development", "hunter", commission-led or OTE-led roles, SDR/BDR, Account Executive (where it means sales), and anything where the main KPI is new revenue.
- **Recruitment agency postings:** Hays, Michael Page, Robert Walters, Reed agency ads, Prospectus, Harris Hill, Sphere, Peas, etc. Keep a blocklist and also detect phrases like "on behalf of our client" or "my client".
- **Agencies as employers:** design, creative, PR, media, marketing and experiential agencies are out, **unless** the agency is sports- or fashion-focused, or (added 2026-12-09) consumer/lifestyle-focused: hospitality, food and drink, travel, entertainment.
- **Traditional corporate finance:** banks, law firms, insurance.

### Perfect match (triggers an instant alert)
All of the following must be true:
1. Passes every hard rule above.
2. Base salary is £60,000 or more, and stated, not guessed.
3. Hybrid working.
4. Sector is fashion, exercise / fitness / sport, education, or women's health.
5. The employer is in-house, not an agency.
6. LLM fit score of 85/100 or higher, with "is_sales" = false at high confidence.

### Outputs
- **Daily at 18:00 UK:** scrape, score and store. Send an instant alert email for any perfect match not alerted before.
- **Friday at 12:00 UK:** digest email listing every unsent, still-live, qualifying role, with ★ perfect matches first. Mark each role as sent.
- **Recipient:** `rachelbostock19@gmail.com`. Optionally BCC Tom.

---

## 2. Architecture (recommended)

```
GitHub Actions (cron)  ──►  Python app  ──►  Sources (ATS APIs, job-board APIs, search X-ray)
        │                       │
        │                       ├──► Normaliser + dedupe
        │                       ├──► Rule filters (cheap)  ──►  LLM classifier (Claude API)
        │                       ├──► Liveness checker
        │                       ├──► Store (SQLite in repo, or Supabase / Google Sheet)
        │                       └──► Email (Gmail API or Resend)
        └── Runs in the cloud, so Tom's laptop can be off
```

- **Language:** Python 3.12.
- **Scheduler:** GitHub Actions cron. It's free and needs no server. Alternatives are a cheap VPS with cron, or Railway or Render cron jobs.
- **Storage:** start with SQLite committed back to the repo by the workflow. That's simple and gives a full history. Move to Supabase or Postgres if it grows. A Google Sheet mirror is optional, so Tom and Rachel can browse everything.
- **LLM:** Anthropic API, using a small, fast model for classification and a stronger model only for borderline cases.
- **Email:** Gmail API (OAuth with a refresh token) sending from Tom's Gmail, or Resend / Postmark from a custom domain for better deliverability.

### Timezone handling
GitHub cron runs in UTC, and the UK switches between GMT and BST.
- Schedule both `0 17 * * *` and `0 18 * * *` UTC. In the script, check whether the London local hour is 18 and exit if not. Do the same for Friday 12:00 with `0 11 * * 5` and `0 12 * * 5`.
- GitHub cron can be delayed by 5–20 minutes. That's fine here.

---

## 3. Repo structure

```
rachel-job-radar/
├── CLAUDE.md                  # copy of sections 1 & 9 of this spec
├── README.md
├── pyproject.toml
├── config/
│   ├── criteria.yaml          # salary floors, locations, sectors, title keywords
│   ├── target_brands.yaml     # brand -> ATS type + slug/URL + sector
│   ├── agency_blocklist.yaml  # recruitment + creative agency names & phrases
│   └── sources.yaml           # which boards/APIs are on, queries per source
├── src/radar/
│   ├── main.py                # CLI: run-daily | send-digest | recheck | backfill
│   ├── models.py              # Job dataclass / pydantic model
│   ├── store.py               # SQLite access, migrations
│   ├── sources/
│   │   ├── greenhouse.py
│   │   ├── lever.py
│   │   ├── ashby.py
│   │   ├── workable.py
│   │   ├── smartrecruiters.py
│   │   ├── workday.py
│   │   ├── teamtailor.py
│   │   ├── successfactors.py  # BBC / big corporates if applicable
│   │   ├── custom_pages.py    # brand careers pages with no public API (Playwright)
│   │   ├── adzuna.py          # UK job-board API
│   │   ├── reed.py            # UK job-board API
│   │   ├── guardian_jobs.py   # RSS
│   │   ├── charityjob.py      # RSS / HTML
│   │   ├── jobs_ac_uk.py      # RSS
│   │   └── search_xray.py     # SerpAPI / Brave / Google CSE X-ray queries
│   ├── normalise.py           # salary parsing, location parsing, title cleaning
│   ├── dedupe.py
│   ├── filters.py             # rule-based pre-filter
│   ├── classify.py            # LLM scoring + extraction
│   ├── liveness.py            # re-check URLs still open
│   ├── emailer.py             # alert + digest, HTML templates
│   └── templates/
│       ├── alert.html.j2
│       └── digest.html.j2
├── data/radar.db
├── tests/
└── .github/workflows/
    ├── daily.yml
    └── friday-digest.yml
```

---

## 4. Data model (table `jobs`)

| Field | Notes |
|---|---|
| `id` | hash of (normalised employer + normalised title + location), used for dedupe |
| `source`, `source_job_id`, `url`, `apply_url` | keep the employer's own URL where possible |
| `employer`, `employer_type` | `in_house` / `recruitment_agency` / `creative_agency` / `unknown` |
| `title`, `description_text` | strip HTML |
| `location_raw`, `is_london`, `is_uk_remote`, `work_pattern` | `onsite` / `hybrid` / `remote` |
| `salary_min`, `salary_max`, `salary_currency`, `salary_period`, `salary_stated` | convert day rates and monthly figures to annual |
| `sector` | `fashion` / `fitness_sport` / `education` / `womens_health` / `media` / `retail` / `other` |
| `is_sales`, `is_sales_confidence` | from the LLM |
| `fit_score` (0–100), `fit_reason`, `watch_outs` | from the LLM |
| `is_perfect_match` | computed from the rules in section 1 |
| `status` | `live` / `closed` / `unknown` |
| `first_seen_at`, `last_seen_at`, `last_checked_at`, `posted_at`, `closing_date` | |
| `alert_sent_at`, `digest_sent_at` | so nothing is sent twice |
| `raw_json` | the original payload, for debugging |

Also add a `runs` table (start, end, counts per source, errors) and a `seen_urls` table so the "missed jobs" backfill is cheap.

---

## 5. Pipeline steps

### 5.1 Collect (daily 18:00)
1. **Target brands first.** For every brand in `target_brands.yaml`, call its ATS API (or Playwright page scrape) and pull all UK/London jobs.
2. **ATS X-ray.** Run search-API queries against Greenhouse, Lever, Ashby, Workable, Teamtailor and Workday domains for the title keywords plus "London". This finds employers not on the brand list.
3. **UK job-board APIs:** Adzuna and Reed, with `minimumSalary=52000`, location London, the title keywords, and remote UK. Agency postings get filtered out later.
4. **Sector feeds:** Guardian Jobs, CharityJob, jobs.ac.uk, Welcome to the Jungle, Work in Startups, BoF Careers, Drapers, Global Sports Jobs, WorkInSport, Escape the City. Prefer RSS or JSON where it exists.
5. **"Old jobs it missed":** each run, also pull everything posted in the last 30 days, not just the last 24 hours. Upsert by `id`, so anything newly discovered gets added even if it's older. Once a week, run a deep backfill with a wider window and more search pages.

### 5.2 Normalise
- **Salary parsing:** handle "£55k–£65k", "£55,000 - £65,000 + bonus", "Competitive", day rates (×220), monthly (×12), "pro rata", and "OTE" (flag it and use the base only).
- **Location parsing:** London boroughs, "Hybrid – 3 days in office", "Remote (UK)", and "EMEA" with a UK hub.
- **Titles:** strip "(12-month FTC)" etc. into a separate `contract_type` field.

### 5.3 Dedupe
- The same role often appears on the ATS, Adzuna, Reed and LinkedIn. Match on fuzzy employer + title + location (RapidFuzz, ratio ≥ 90) and keep the employer-ATS version as the main record.

### 5.4 Cheap rule filter (before spending any LLM tokens)
- Drop roles where the title matches the sales blocklist (`Sales`, `Business Development`, `BDR`, `SDR`, `New Business`, `Account Executive` unless the context is client services).
- Drop employers on the agency blocklist, plus descriptions containing agency phrases.
- Drop roles with a stated salary max under £52k.
- Drop roles outside London or remote-UK.
- Drop banks, law firms and insurers (keyword and employer list).

### 5.5 LLM classify (Claude API)
Send the title, employer, location, salary text and the first ~3,000 characters of the description. Ask for **strict JSON**:

```json
{
  "is_client_services_or_am": true,
  "is_sales": false,
  "is_sales_confidence": 0.9,
  "sales_evidence": "mentions 'renewals and upsell' but no quota",
  "employer_type": "in_house",
  "sector": "womens_health",
  "work_pattern": "hybrid",
  "salary_min": 60000,
  "salary_max": 70000,
  "salary_stated": true,
  "fit_score": 88,
  "fit_reason": "One-line reason",
  "watch_outs": "One-line caveat"
}
```

- Put the full rules from section 1 in the system prompt, with 5–10 labelled examples (good fit, sales-disguised-as-AM, agency post, etc.).
- Cache classifications by `id` so each job is only classified once.
- If the result is borderline (fit score 70–84, or sales confidence below 0.7), re-run on the stronger model.

### 5.6 Liveness check
- On first sight, and again every day for anything unsent, fetch the employer URL.
- Mark the role `closed` if it returns 404 or 410, redirects to a generic careers page, contains phrases like "no longer accepting applications", "this job has expired", "position has been filled" or "job was removed", or has a closing date in the past.
- ATS APIs make this easy: if the job disappears from the board's JSON, it's closed.
- Never put `closed` or `unknown` jobs in a digest. Re-check everything in the Friday digest on the morning it sends.

### 5.7 Perfect-match alert (daily run)
- For each job where `is_perfect_match` is true, `status` is `live` and `alert_sent_at` is empty, send an email straight away. Use one email per job, or one combined email if there are several.
- **Subject:** `🔥 Perfect match: {title} at {employer}`
- **Body:** the title, employer, salary, pattern, closing date, why it fits, watch-outs and the apply link.
- Also add the job to Friday's digest at the top, marked "already alerted".

### 5.8 Friday digest (12:00 UK)
- Select every job that is `live`, qualifying, not yet digested, and has a fit score of 60 or more.
- Run the liveness check again first.
- Sort perfect matches (★) first, then by fit score.
- Cap the digest at about 10 roles, and say how many more were found. Quality over quantity.
- **Sections:** ★ Perfect matches, Strong matches, "Still open, closing soon" (previously sent roles closing within 7 days), and "Target brands with nothing this week".
- **Subject:** `Weekly roles digest – {date}`
- Mark each sent role with `digest_sent_at`.

---

## 6. Target brands config (`target_brands.yaml`)

Claude Code should work out each brand's ATS. Open the careers page and look at the network requests and the apply-link domains. Confirmed so far: Strava (greenhouse/strava), Flo Health (greenhouse/flohealth), Peppy (lever_eu/peppy).

**To discover and fill in:** BBC (incl. BBC Studios), ITV, ASOS, Marks & Spencer, Lululemon, Adidas, New Balance, Salomon, Jubel, Sainsbury's, TALA, Saucony, Nike, Runna, Abercrombie & Fitch, Le Creuset, Crocs and Under Armour.

**Extra suggestions:** Gymshark, Third Space, Hyrox, Peloton UK, Whoop, On Running, Sweaty Betty, Represent, Elvie, Maven, Hertility, Juniper, Teach First, Ark, Oak National Academy, The Open University, Coursera UK, FutureLearn and Multiverse.

### Useful public endpoints (verify during the build)
- **Greenhouse:** `https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true`
- **Lever:** `https://api.lever.co/v0/postings/{slug}?mode=json` (EU: `api.eu.lever.co`)
- **Ashby:** `https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true`
- **SmartRecruiters:** `https://api.smartrecruiters.com/v1/companies/{id}/postings`
- **Workday:** `POST https://{tenant}.wd{N}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` with a JSON body for search text and location
- **Workable:** account jobs API or the widget JSON
- **Teamtailor:** check for an RSS or JSON feed on the careers subdomain
- **Adzuna:** `https://api.adzuna.com/v1/api/jobs/gb/search/{page}?app_id=..&app_key=..&what=..&where=London&salary_min=52000` (free key)
- **Reed:** `https://www.reed.co.uk/api/1.0/search?keywords=..&locationName=London&minimumSalary=52000` (free key, basic auth)
- **X-ray search:** SerpAPI, Brave Search API or Google Programmable Search

---

## 7. Config: criteria and keywords

See `config/criteria.yaml`.

---

## 8. Ops, secrets, safety

### GitHub Actions secrets
- `ANTHROPIC_API_KEY`
- `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`
- `REED_API_KEY`
- `SERPAPI_KEY` (or Brave)
- `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` (or `RESEND_API_KEY`)
- `RECIPIENT_EMAIL`
- `ADMIN_EMAIL` for error reports to Tom

### Politeness and terms
- Use official APIs and RSS feeds first.
- Respect robots.txt and rate limits: about 1 request per second per domain, with retry and backoff.
- Use a clear User-Agent.
- Do **not** scrape LinkedIn or Indeed directly, as their terms ban it. Use the X-ray search results or the job-board APIs instead.

### Reliability
- One failing source must never kill the run: wrap each source in try/except and log the error to the `runs` table.
- Email Tom a short run report if any source errors three days in a row, or if a run finds zero jobs.

### Cost control
- Apply the rule filters before the LLM.
- Cache classifications.
- Cap LLM calls per run (for example 300).

### Testing
- Unit tests for the salary and location parsers.
- Fixture tests for each source (saved JSON responses).
- A golden set of 30 hand-labelled jobs to test the classifier's accuracy, especially sales vs not sales.

### Dry-run mode
- `--dry-run` writes the emails to `out/*.html` instead of sending them.

---

## 9. Build phases (do them in order)

1. **Skeleton:** repo, config files, SQLite store, Job model, CLI, and `--dry-run`.
2. **ATS sources:** Greenhouse, Lever and Ashby, plus brand discovery for all target brands. Start with Strava, Flo Health and Peppy.
3. **Workday and SmartRecruiters:** many big brands (Nike, Lululemon, Under Armour and similar) are likely on these.
4. **Job-board APIs:** Adzuna and Reed, with the agency filter.
5. **X-ray search source:** search-API queries across ATS domains.
6. **Sector feeds:** Guardian Jobs, CharityJob, jobs.ac.uk and the others.
7. **Normalise, dedupe and rule filter**, with unit tests.
8. **LLM classifier:** prompt, JSON schema validation and caching. Test it against the golden set.
9. **Liveness checker.**
10. **Emails:** alert and digest templates, sent through Gmail API or Resend. Send a test to Tom first.
11. **GitHub Actions:** daily and Friday workflows, timezone guard, and committing the DB back to the repo.
12. **Monitoring:** run reports and failure emails.
13. **Optional:** a Google Sheet mirror of all live jobs, and a feedback loop.

---

## 10. Working agreement
Build phases in order. After each phase, run the tests and show a dry-run result before moving on. Ask for API keys only when a phase needs them. Do not scrape LinkedIn or Indeed directly. Use `--dry-run` for all emails until Tom says "go live".

## 11. Before going live
- Pause or delete the existing Claude scheduled task "Weekly job digest for Rachel", so Rachel doesn't get two Friday emails.
- Send one dry-run digest to Tom, review it, then switch the recipient to Rachel.
