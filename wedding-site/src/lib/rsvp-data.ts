import "server-only";

import { db } from "@/lib/db";
import { getEventSettings, isPast } from "@/lib/settings";
import type { AccessLevel, RsvpStatus } from "@/generated/prisma/enums";

export type GuestDTO = {
  id: string;
  name: string;
  isChild: boolean;
  day1Status: RsvpStatus;
  day1Dietary: string;
  day2Status: RsvpStatus;
  day2Dietary: string;
};

export type HouseholdRsvpDTO = {
  id: string;
  inviteCode: string;
  name: string;
  email: string | null;
  songRequest: string;
  day1Access: AccessLevel;
  day2Access: AccessLevel;
  guests: GuestDTO[];
  day1Locked: boolean;
  day2GeneralLocked: boolean;
  day1Deadline: Date | null;
  day2Deadline: Date | null;
  day2TentativeDeadline: Date;
};

export async function getHouseholdByInviteCode(
  code: string
): Promise<HouseholdRsvpDTO | null> {
  const household = await db.household.findUnique({
    where: { inviteCode: code },
    include: { guests: { orderBy: { createdAt: "asc" } } },
  });
  if (!household) return null;

  const settings = await getEventSettings();

  return {
    id: household.id,
    inviteCode: household.inviteCode,
    name: household.name,
    email: household.email,
    songRequest: household.songRequest ?? "",
    day1Access: household.day1Access,
    day2Access: household.day2Access,
    day1Deadline: settings.day1Deadline,
    day2Deadline: settings.day2Deadline,
    day2TentativeDeadline: settings.day2TentativeDeadline,
    day1Locked: isPast(settings.day1Deadline),
    day2GeneralLocked: isPast(settings.day2Deadline),
    guests: household.guests.map((g) => ({
      id: g.id,
      name: g.name,
      isChild: g.isChild,
      day1Status: g.day1Status,
      day1Dietary: g.day1Dietary ?? "",
      day2Status: g.day2Status,
      day2Dietary: g.day2Dietary ?? "",
    })),
  };
}

/** A guest's Day 2 field can still be edited past the general deadline if
 * they're TENTATIVE, up until the tentative-conversion deadline. */
export function canEditDay2(
  currentStatus: RsvpStatus,
  household: Pick<HouseholdRsvpDTO, "day2GeneralLocked" | "day2Deadline" | "day2TentativeDeadline">
): boolean {
  if (!household.day2GeneralLocked) return true;
  if (currentStatus === "TENTATIVE") {
    return !isPast(household.day2TentativeDeadline);
  }
  return false;
}

export type RsvpGuestInput = {
  guestId: string;
  day1Status?: Extract<RsvpStatus, "ATTENDING" | "NOT_ATTENDING">;
  day1Dietary?: string;
  day2Status?: Extract<RsvpStatus, "ATTENDING" | "NOT_ATTENDING" | "TENTATIVE">;
  day2Dietary?: string;
};

export type SubmitRsvpInput = {
  inviteCode: string;
  email?: string;
  songRequest?: string;
  guests: RsvpGuestInput[];
};

export type SubmitRsvpResult =
  | { ok: true; household: HouseholdRsvpDTO }
  | { ok: false; error: string };

export async function submitRsvp(input: SubmitRsvpInput): Promise<SubmitRsvpResult> {
  const household = await getHouseholdByInviteCode(input.inviteCode);
  if (!household) return { ok: false, error: "Invite not found." };

  const validGuestIds = new Set(household.guests.map((g) => g.id));
  for (const g of input.guests) {
    if (!validGuestIds.has(g.guestId)) {
      return { ok: false, error: "That guest isn't part of this invite." };
    }
  }

  await db.$transaction(async (tx) => {
    if (input.email || input.songRequest !== undefined) {
      await tx.household.update({
        where: { id: household.id },
        data: {
          ...(input.email ? { email: input.email } : {}),
          ...(input.songRequest !== undefined ? { songRequest: input.songRequest || null } : {}),
        },
      });
    }

    for (const guestInput of input.guests) {
      const guest = household.guests.find((g) => g.id === guestInput.guestId)!;
      const data: Record<string, unknown> = {};

      if (household.day1Access !== "NONE" && !household.day1Locked && guestInput.day1Status) {
        data.day1Status = guestInput.day1Status;
        data.day1Dietary = guestInput.day1Status === "ATTENDING" ? guestInput.day1Dietary || null : null;
      }

      if (
        household.day2Access !== "NONE" &&
        canEditDay2(guest.day2Status, household) &&
        guestInput.day2Status
      ) {
        data.day2Status = guestInput.day2Status;
        data.day2Dietary = guestInput.day2Status === "ATTENDING" ? guestInput.day2Dietary || null : null;
        if (guestInput.day2Status !== "TENTATIVE") {
          data.day2ReminderSentAt = null;
        }
      }

      if (Object.keys(data).length > 0) {
        await tx.guest.update({ where: { id: guestInput.guestId }, data });
      }
    }
  });

  const updated = await getHouseholdByInviteCode(input.inviteCode);
  return updated ? { ok: true, household: updated } : { ok: false, error: "Something went wrong." };
}
