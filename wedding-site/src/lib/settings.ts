import "server-only";

import { db } from "@/lib/db";

export const SETTING_KEYS = {
  day1Deadline: "day1_deadline",
  day2Deadline: "day2_deadline",
  day2TentativeDeadline: "day2_tentative_deadline",
} as const;

// Per the brief: Day 1 deadline is an open question (left unset until Tom &
// Rachel decide). Day 2's tentative-conversion deadline is fixed at 6 months
// before the wedding, so it ships with a default even though it's editable.
export const DEFAULT_DAY2_TENTATIVE_DEADLINE = "2027-04-01T23:59:59.000Z";

export type EventSettings = {
  day1Deadline: Date | null;
  day2Deadline: Date | null;
  day2TentativeDeadline: Date;
};

function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export async function getEventSettings(): Promise<EventSettings> {
  const rows = await db.setting.findMany({
    where: { key: { in: Object.values(SETTING_KEYS) } },
  });
  const map = new Map(rows.map((r) => [r.key, r.value]));

  return {
    day1Deadline: parseDate(map.get(SETTING_KEYS.day1Deadline)),
    day2Deadline: parseDate(map.get(SETTING_KEYS.day2Deadline)),
    day2TentativeDeadline:
      parseDate(map.get(SETTING_KEYS.day2TentativeDeadline)) ??
      new Date(DEFAULT_DAY2_TENTATIVE_DEADLINE),
  };
}

export async function setSetting(key: string, value: string | null) {
  if (value === null || value === "") {
    await db.setting.deleteMany({ where: { key } });
    return;
  }
  await db.setting.upsert({
    where: { key },
    update: { value },
    create: { key, value },
  });
}

export function isPast(date: Date | null): boolean {
  if (!date) return false;
  return Date.now() > date.getTime();
}
