# Job Radar: how to build one for someone new

This explains what we built for Rachel, what to copy, what to change, and what we learnt
the hard way. It is for setting up the same radar for another job-seeker quickly.

*Written 9 Dec 2026. Phases 1–6 are built and tested (142 tests). Phase 7 is started.
Phases 8–13 are not built yet.*

---

## 1. What it does

- **Every day at 18:00 UK:** collect new roles from several kinds of source, throw out the
  obvious misses, score the rest, store them in SQLite, and send an instant email for any
  perfect match.
- **Every Friday at 12:00 UK:** send a digest with perfect matches first, then strong
  matches, a closing-soon list, and the target brands that had nothing. Each role is sent
  only once.
- Every role links straight to its own page. Search pages and generic careers pages are not
  good enough.
- Emails use the fun "🔥 Hot to trot!" style: sector emoji tags, a 👀 Heads up box and
  👉 buttons.

## 2. Gather these from the new person first (about 30 minutes)

Most of the rework on Rachel's build came from learning these things late. Ask up front:

1. **Their current job advert or job description.** It's the best guide to level and duties.
   Save it as `docs/current_role.md`.
2. **Role families**, which are wider than job titles. Rachel's ended up as client services,
   account management, client/customer success, partnerships, member/partner relations, and
   delivery/project roles in her area.
3. **What they don't want to do day to day.** For Rachel that meant:
   - Sales, including commercial targets on existing accounts (renewals, upsell quotas,
     "growing client accounts"). Organic growth as part of looking after clients is fine;
     being measured on revenue is not.
   - Roles that are too senior (Head of, Director).
   - Dull subject matter. Annual reporting and sustainability were out; consumer,
     lifestyle and culture work was in.
   - Project manager roles needing PRINCE2-type qualifications, technical roles, or
     specialist ones.
4. **Location, working pattern, minimum base pay**, and what counts as a perfect match
   (Rachel: £60k stated, hybrid, in-house, a favourite sector).
5. **Employer exclusions:** recruiters, banks, law firms, insurers. Ask whether agencies are
   allowed and which kinds. Rachel's rule: sports, fashion and consumer/lifestyle agencies
   only (hospitality, food and drink, travel, entertainment).
6. **Favourite sectors and a list of target brands**, roughly 100–150 names.
7. **Three to five roles they'd love and three they'd hate**, with a reason for each. These
   become the classifier's examples and golden set.
8. **Recipient email**, and whether anyone should get a BCC.

> Main lesson: **judge roles by their responsibilities, not their titles.** The first
> hand-picked shortlist failed because the titles fitted but the duties were sales or too
> senior.

## 3. What to copy and what to change

| Copy unchanged (generic code) | Change per person (config + docs) |
|---|---|
| `src/radar/**`: models, store, pipeline, filters, emailer, all source readers | `config/criteria.yaml`: titles, families, pay, technical markers, excluded qualifications, perfect-match rules |
| `tests/**` and fixtures | `config/target_brands.yaml`: their brands, run through `radar discover` |
| `SPEC.md` structure | `config/agency_blocklist.yaml`: agency rule and exception markers |
| | `config/sources.yaml`: X-ray term groups and places |
| | `docs/current_role.md`, `CLAUDE.md` rules section, `SPEC.md` §1 |
| | Email wording in `src/radar/templates/*.j2` (name, footer) and the recipient in `.env` |

The name "Rachel" appears in templates, the CLI description and docs. Search for it and
replace it.

## 4. Build order and the state of each phase

| # | Phase | State | Notes |
|---|---|---|---|
| 1 | Skeleton: config, SQLite store, Job model, CLI, `--dry-run` | ✅ | Dry run writes `out/*.html` |
| 2 | Greenhouse, Lever, Ashby readers + `radar discover` | ✅ | `discover` probes public ATS APIs to find each brand's board |
| 3 | Workday, SmartRecruiters, Workable, Teamtailor, Personio, Recruitee, SuccessFactors, Oracle | ✅ | 62 of 139 Rachel brands wired up (14 found by `radar ats-detect`); see `docs/ats-coverage-*.md` for the rest |
| 4 | Adzuna + Reed APIs, agency filter | ✅ | Built on synthetic fixtures; needs keys and a live run |
| 5 | X-ray search through SerpApi | ✅ | See §5 |
| 6 | Sector feeds: Escape the City, jobs.ac.uk, Global Sports Jobs | ✅ | Pick feeds that suit the new person's sectors |
| 7 | Normalise, dedupe, rule filter | 🟡 | `filters.rule_reason` is done: title exclusions, too-technical titles, PM qualifications |
| 8 | Claude classifier (JSON, caching, golden set) | ⬜ | Use the person's love/hate examples |
| 9 | Liveness checker | ⬜ | Must fetch the **page**: APIs can list roles whose page is already 404 |
| 10 | Real email (Gmail API or Resend) | ⬜ | Send to the builder first, then "go live" |
| 11 | GitHub Actions: daily + Friday, timezone guard, commit the DB back | ⬜ | Workflows live in the repo root |
| 12 | Monitoring and failure emails | ⬜ | |
| 13 | Optional Google Sheet mirror and feedback loop | ⬜ | |

Run `pytest` and show a dry run after every phase.

## 5. Sources: what each one finds

1. **Target brands (ATS APIs):** free and reliable, but only covers the brands you list.
2. **Job-board APIs (Adzuna, Reed):** broad, with lots of noise and recruiters.
3. **X-ray search (SerpApi → Google):** finds employers you didn't know about. It searches
   `site:<ATS domain>` with title terms and "London", then reads **the whole board** of each
   hit with the existing readers, free for 45 days.
   - Free plan: **250 searches a month**, shared by every run that uses the key.
     `account.json` is free to call.
   - Pacing: (left − 15 reserve) ÷ days to renewal, minus searches already made that day,
     with a maximum of 8 per run. A dry run still uses searches.
   - Google drops the `site:` filter when ORs are bracketed and combined with a past-week
     filter, or when there are 4+ long terms. Use bare ORs, about 3 terms per group, and
     `qdr:m`.
   - Seven ATS domains × eight term groups gives 56 queries, which takes about 8 days to
     cycle through.
4. **Sector feeds:** sitemaps or listings, with job pages fetched only for role-family titles.
5. **Next idea: open-web X-ray.** Search like a person, e.g.
   `hiring london "senior account manager" -revenue -sales -negotiation -jobs -vacancies -FTC -contract`.
   This finds roles on employers' own careers pages (Screen Pilot was found this way). It is
   noisy, and pages often lack JobPosting markup, so you have to detect vacancy wording.

**Never** scrape LinkedIn or Indeed. Respect robots.txt (VML disallows it). Make about
1 request per second per domain, and set a clear User-Agent.

## 6. Pitfalls we hit

- "New South Wales" matched the UK filter on "Wales". The UK regex now uses
  `(?<!new south )wales`.
- Use whole-word matching for exclusions ("Wholesale" must not trigger "sale").
- Never put API keys in URL strings. Pass them via `params=`/`auth=`. Error messages are
  saved in the committed `runs` table and have query strings removed.
- Tests must never touch the network. `conftest.py` blocks sockets; use saved fixtures and
  trim the real responses.
- If one source fails, the run must carry on: catch the error, log it to `runs`, continue.
- Workday and some boards answer 429 or 503. Treat those as "try again tomorrow".
- Brand slug guesses often hit a **different** company with the same name. Check each one
  (the list is at the top of `target_brands.yaml`).
- New titles such as "project manager" find many low-paid university roles. Pair them with
  context words (agency, brand, campaign, events) rather than searching for them alone.

## 7. Keys and costs

| Key | For | Cost |
|---|---|---|
| `SERPAPI_KEY` | X-ray | Free, 250 searches/month |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Adzuna | Free tier |
| `REED_API_KEY` | Reed (basic auth username) | Free |
| `ANTHROPIC_API_KEY` | Phase 8 classifier | Pennies a day if the rule filter runs first and results are cached |
| Gmail/Resend | Phase 10 email | Free at this volume |

Keep keys in `.env` locally and in GitHub Actions secrets later. Never commit them.

## 8. Fastest way to start for someone new

1. Copy the `rachel-job-radar/` folder into a new repo (or a new subfolder). Delete the old
   person's database: `data/radar.db`.
2. Collect the answers from §2.
3. Open Claude Code in that folder and give it this prompt:

   > Read CLAUDE.md, SPEC.md and docs/BUILD_PLAYBOOK.md. This radar is for a new person:
   > [name, email]. Their current role advert is in docs/current_role.md. Update the rules in
   > CLAUDE.md and SPEC.md §1, config/criteria.yaml, config/agency_blocklist.yaml,
   > config/sources.yaml (X-ray term groups) and the templates for them. Replace
   > target_brands.yaml with this list and run `radar discover`: [brands]. Then run pytest and a
   > dry run (`radar run-daily --dry-run`, `radar send-digest --dry-run --force`) and show me
   > the 5 best roles **judged on their responsibilities**, each linked to its own page.
   > All email stays --dry-run.

   Then run `radar ats-detect` to see which job system each unconnected brand uses, and build
   readers for the most common ones first (put careers URLs in `config/careers_urls.yaml`;
   `--lookup N` finds missing ones with N SerpApi searches).
4. Go through that shortlist with the person. Turn every 👍/👎 and the reason into a rule
   or a classifier example.
5. Then build phases 7–12, in order.

Expect the first useful shortlist within a day. Expect one or two rounds of feedback before
the results feel right; most of that time goes on §2.
