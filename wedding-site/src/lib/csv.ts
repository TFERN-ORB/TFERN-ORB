import "server-only";

import { tierLabel } from "@/lib/tier";
import type { Household, Guest } from "@/generated/prisma/client";

function csvCell(value: string | null | undefined): string {
  const v = value ?? "";
  if (/[",\n]/.test(v)) {
    return `"${v.replace(/"/g, '""')}"`;
  }
  return v;
}

export function householdsToCsv(households: (Household & { guests: Guest[] })[]): string {
  const header = [
    "Household",
    "Invite Code",
    "Tier",
    "Email",
    "Phone",
    "Guest Name",
    "Is Child",
    "Day 1 Status",
    "Day 1 Dietary",
    "Day 2 Status",
    "Day 2 Dietary",
    "Song Request",
    "Notes",
  ];

  const rows: string[][] = [];

  for (const h of households) {
    const tier = tierLabel(h.day1Access, h.day2Access);
    if (h.guests.length === 0) {
      rows.push([
        h.name,
        h.inviteCode,
        tier,
        h.email ?? "",
        h.phone ?? "",
        "",
        "",
        "",
        "",
        "",
        "",
        h.songRequest ?? "",
        h.notes ?? "",
      ]);
      continue;
    }
    for (const g of h.guests) {
      rows.push([
        h.name,
        h.inviteCode,
        tier,
        h.email ?? "",
        h.phone ?? "",
        g.name,
        g.isChild ? "Yes" : "No",
        h.day1Access !== "NONE" ? g.day1Status : "N/A",
        g.day1Dietary ?? "",
        h.day2Access !== "NONE" ? g.day2Status : "N/A",
        g.day2Dietary ?? "",
        h.songRequest ?? "",
        h.notes ?? "",
      ]);
    }
  }

  const lines = [header, ...rows].map((row) => row.map(csvCell).join(","));
  return lines.join("\r\n");
}
