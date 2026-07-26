import "server-only";

import { db } from "@/lib/db";
import { isAdminAuthenticated } from "@/lib/auth";
import { generateInviteCode } from "@/lib/invite-code";
import type { AccessLevel } from "@/generated/prisma/enums";

async function requireAdmin() {
  const ok = await isAdminAuthenticated();
  if (!ok) throw new Error("Unauthorized");
}

export async function listHouseholdsWithGuests() {
  await requireAdmin();
  return db.household.findMany({
    include: { guests: { orderBy: { createdAt: "asc" } } },
    orderBy: { createdAt: "asc" },
  });
}

export async function getHousehold(id: string) {
  await requireAdmin();
  return db.household.findUnique({
    where: { id },
    include: { guests: { orderBy: { createdAt: "asc" } } },
  });
}

export type HouseholdInput = {
  name: string;
  email?: string;
  phone?: string;
  day1Access: AccessLevel;
  day2Access: AccessLevel;
  notes?: string;
  guestNames: string[];
};

export async function createHousehold(input: HouseholdInput) {
  await requireAdmin();
  const inviteCode = await generateInviteCode(input.name);

  return db.household.create({
    data: {
      name: input.name,
      email: input.email || null,
      phone: input.phone || null,
      day1Access: input.day1Access,
      day2Access: input.day2Access,
      notes: input.notes || null,
      inviteCode,
      guests: {
        create: input.guestNames
          .map((n) => n.trim())
          .filter(Boolean)
          .map((name) => ({ name })),
      },
    },
    include: { guests: true },
  });
}

export type HouseholdUpdateInput = {
  name: string;
  email?: string;
  phone?: string;
  day1Access: AccessLevel;
  day2Access: AccessLevel;
  notes?: string;
};

export async function updateHousehold(id: string, input: HouseholdUpdateInput) {
  await requireAdmin();
  return db.household.update({
    where: { id },
    data: {
      name: input.name,
      email: input.email || null,
      phone: input.phone || null,
      day1Access: input.day1Access,
      day2Access: input.day2Access,
      notes: input.notes || null,
    },
  });
}

export async function deleteHousehold(id: string) {
  await requireAdmin();
  await db.household.delete({ where: { id } });
}

export async function addGuest(householdId: string, name: string, isChild: boolean) {
  await requireAdmin();
  return db.guest.create({ data: { householdId, name, isChild } });
}

export async function updateGuestName(guestId: string, name: string, isChild: boolean) {
  await requireAdmin();
  return db.guest.update({ where: { id: guestId }, data: { name, isChild } });
}

export async function deleteGuest(guestId: string) {
  await requireAdmin();
  await db.guest.delete({ where: { id: guestId } });
}

export async function regenerateInviteCode(householdId: string) {
  await requireAdmin();
  const household = await db.household.findUniqueOrThrow({ where: { id: householdId } });
  const inviteCode = await generateInviteCode(household.name);
  return db.household.update({ where: { id: householdId }, data: { inviteCode } });
}

export async function isAdminRequestAuthorized() {
  return isAdminAuthenticated();
}
