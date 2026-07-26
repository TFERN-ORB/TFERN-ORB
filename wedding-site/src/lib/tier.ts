import type { AccessLevel } from "@/generated/prisma/enums";

/** Human-readable label for a household's combination of day1/day2 access,
 * matching the three guest tiers from the brief (full weekend, day 1 only,
 * evening only) plus the mixed cases the flexible access model allows. */
export function tierLabel(day1Access: AccessLevel, day2Access: AccessLevel): string {
  if (day1Access === "FULL" && day2Access === "FULL") return "Day 1 + Day 2 (full weekend)";
  if (day1Access === "FULL" && day2Access === "NONE") return "Day 1 only";
  if (day1Access === "NONE" && day2Access === "FULL") return "Day 2 only";
  if (day1Access === "FULL" && day2Access === "EVENING") return "Day 1 (full) + Day 2 (evening)";
  if (day1Access === "EVENING" && day2Access === "FULL") return "Day 1 (evening) + Day 2 (full)";

  const evenings: string[] = [];
  if (day1Access === "EVENING") evenings.push("Day 1");
  if (day2Access === "EVENING") evenings.push("Day 2");
  if (evenings.length > 0) return `Evening only (${evenings.join(" & ")})`;

  return "No access set";
}
