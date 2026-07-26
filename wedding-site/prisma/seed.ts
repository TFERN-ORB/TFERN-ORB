import { PrismaBetterSqlite3 } from "@prisma/adapter-better-sqlite3";
import { PrismaClient } from "../src/generated/prisma/client";

// Keep in sync with src/lib/settings.ts.
const DAY2_TENTATIVE_DEADLINE_KEY = "day2_tentative_deadline";
const DEFAULT_DAY2_TENTATIVE_DEADLINE = "2027-04-01T23:59:59.000Z";

async function main() {
  const url = process.env.DATABASE_URL ?? "file:./dev.db";
  const db = new PrismaClient({ adapter: new PrismaBetterSqlite3({ url }) });

  await db.setting.upsert({
    where: { key: DAY2_TENTATIVE_DEADLINE_KEY },
    update: {},
    create: { key: DAY2_TENTATIVE_DEADLINE_KEY, value: DEFAULT_DAY2_TENTATIVE_DEADLINE },
  });

  console.log("Seeded default settings (Day 2 tentative-conversion deadline: 1 April 2027).");
  console.log("Day 1 deadline left unset — set it from /admin/settings once confirmed.");

  await db.$disconnect();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
