// Thin trigger for the Day 2 tentative-reminder cron endpoint. Intended to be
// run from a host crontab or scheduled CI job pointed at a *running*
// deployment of this site (the endpoint does the actual work — see
// src/app/api/cron/day2-reminders/route.ts).
//
// Usage: SITE_URL=https://your-site CRON_SECRET=... npm run send-day2-reminders

const siteUrl = process.env.SITE_URL;
const cronSecret = process.env.CRON_SECRET;

if (!siteUrl || !cronSecret) {
  console.error("SITE_URL and CRON_SECRET environment variables are required.");
  process.exit(1);
}

async function main() {
  const res = await fetch(new URL("/api/cron/day2-reminders", siteUrl), {
    method: "POST",
    headers: { Authorization: `Bearer ${cronSecret}` },
  });

  const body = await res.text();
  if (!res.ok) {
    console.error(`Request failed (${res.status}): ${body}`);
    process.exit(1);
  }

  console.log(body);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
