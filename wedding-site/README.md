# Tom & Rachel's wedding site

A Next.js site with a guest-tiered, invite-code RSVP system and a
password-protected admin dashboard for tracking responses.

## Stack

- Next.js 16 (App Router, Server Actions)
- Prisma 7 + SQLite (via the `better-sqlite3` driver adapter)
- Tailwind CSS 4
- Nodemailer for confirmation/reminder emails

## How the guest tiers work

Rather than a fixed enum of "tiers", each **household** has independent
access levels for Day 1 and Day 2 (`NONE` / `FULL` / `EVENING`). The three
tiers from the brief are just combinations of these:

| Tier                     | Day 1 access | Day 2 access |
| ------------------------ | ------------ | ------------ |
| Day 1 + Day 2 (weekend)  | `FULL`       | `FULL`       |
| Day 1 only               | `FULL`       | `NONE`       |
| Evening only             | `NONE`/`FULL`* | `EVENING`  |

\* Evening-only can apply independently to either day, or both — e.g. a
household could be `EVENING` for Day 1 and `NONE` for Day 2, or `EVENING` for
both. The RSVP page only ever shows sections the household has access to,
and copy adjusts ("Day 1" vs "Day 1 evening reception") based on the level.

Each guest inside a household has their **own** RSVP status per day
(`PENDING` / `ATTENDING` / `NOT_ATTENDING` / `TENTATIVE`), so a household of
4 can split answers per person and per day. `TENTATIVE` is only offered for
Day 2, per the brief.

## Local development

```bash
npm install
npm run db:generate   # generate the Prisma client
npx prisma migrate dev  # create/apply the SQLite schema (first run only)
npm run db:seed       # seed default settings (Day 2 tentative deadline)
npm run dev
```

Visit `http://localhost:3000`. Admin is at `/admin` (password from
`ADMIN_PASSWORD`, see below).

Copy `.env.example` to `.env` and fill in values — see the comments in that
file for what each variable does. In local dev, if SMTP isn't configured,
emails are skipped and logged to the console instead of failing.

## Adding guests

There's no CSV import yet — add households (and their guests) from
`/admin/households/new`. This generates a unique invite code/link
(`/rsvp/<code>`) per household, which you send to guests directly.

## Admin dashboard (`/admin`)

- Overview table: per household — tier, guests, Day 1/Day 2 status per
  guest, dietary notes, song requests, and a flag if the Day 1 deadline
  hasn't been set yet (per the brief, that deadline was still an open
  question at build time).
- **Export CSV** — one row per guest, suitable for opening in a
  spreadsheet.
- `/admin/settings` — set the Day 1 deadline (leave blank while TBC), the
  Day 2 deadline, and the Day 2 tentative-conversion deadline (defaults to
  1 April 2027, per the brief).
- Household detail page — edit access levels/contact info, manage guests,
  copy the invite link, regenerate the invite code, or delete the
  household.

RSVP answers lock automatically once the relevant deadline passes — except
a guest marked `TENTATIVE` for Day 2, who can still change their answer
until the Day 2 tentative-conversion deadline.

## Day 2 tentative reminders

Guests who choose "tentative" for Day 2 should get a nudge as their
deadline approaches. This is implemented as an authenticated endpoint
rather than an in-process scheduler, since serverless/hosted deployments
can't rely on a long-running Node process:

- `POST /api/cron/day2-reminders` with header `Authorization: Bearer
$CRON_SECRET` — emails any household with a `TENTATIVE` Day 2 guest once
  the tentative deadline is within 30 days (and at most once every 14 days
  per guest, to avoid spamming).
- `scripts/send-day2-reminders.ts` — a thin wrapper that calls the endpoint
  above; run it with `SITE_URL` and `CRON_SECRET` set:
  ```bash
  SITE_URL=https://your-site CRON_SECRET=... npm run send-day2-reminders
  ```

To schedule it, point any external scheduler at that endpoint/script. For
example, a GitHub Actions workflow (not included by default, since it needs
secrets configured for your deployment):

```yaml
name: Day 2 RSVP reminders
on:
  schedule:
    - cron: "0 8 * * *" # daily at 08:00 UTC
jobs:
  remind:
    runs-on: ubuntu-latest
    steps:
      - run: |
          curl -sf -X POST "${{ secrets.SITE_URL }}/api/cron/day2-reminders" \
            -H "Authorization: Bearer ${{ secrets.CRON_SECRET }}"
```

## Deployment

`npm run build && npm start` runs the production server on `$PORT`
(defaults to 3000). Make sure `DATABASE_URL` points at a writable, persisted
path, and run `npx prisma migrate deploy` before starting the app for the
first time (or whenever the schema changes).

A `Dockerfile` and `docker-compose.yml` are included as a starting point for
self-hosting (they mount a volume for the SQLite file at `/data`) — review
and adjust them for your target environment before relying on them in
production, they haven't been exercised against a real Docker daemon in this
build.

## Environment variables

See `.env.example`. In short: `DATABASE_URL`, `ADMIN_PASSWORD`,
`ADMIN_SESSION_SECRET`, `CRON_SECRET`, and the `SMTP_*` / `EMAIL_FROM`
variables for outgoing email.

## Known open item from the brief

The Day 1 RSVP deadline wasn't decided at build time — it's left unset
(shown as "TBC" everywhere) until set from `/admin/settings`.
