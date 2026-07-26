"use server";

import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { destroyAdminSession, isAdminAuthenticated } from "@/lib/auth";
import {
  createHousehold,
  updateHousehold,
  deleteHousehold,
  addGuest,
  updateGuestName,
  deleteGuest,
  regenerateInviteCode,
  type HouseholdInput,
  type HouseholdUpdateInput,
} from "@/lib/admin-data";
import { setSetting, SETTING_KEYS } from "@/lib/settings";
import type { AccessLevel } from "@/generated/prisma/enums";

export async function logoutAction() {
  await destroyAdminSession();
  redirect("/admin/login");
}

function accessLevel(formData: FormData, key: string): AccessLevel {
  const value = String(formData.get(key) ?? "NONE");
  return value === "FULL" || value === "EVENING" ? value : "NONE";
}

export type FormState = { error?: string };

export async function createHouseholdAction(_prevState: FormState, formData: FormData): Promise<FormState> {
  const name = String(formData.get("name") ?? "").trim();
  if (!name) return { error: "Household name is required." };

  const guestNames = String(formData.get("guestNames") ?? "")
    .split("\n")
    .map((n) => n.trim())
    .filter(Boolean);

  const input: HouseholdInput = {
    name,
    email: String(formData.get("email") ?? "").trim() || undefined,
    phone: String(formData.get("phone") ?? "").trim() || undefined,
    day1Access: accessLevel(formData, "day1Access"),
    day2Access: accessLevel(formData, "day2Access"),
    notes: String(formData.get("notes") ?? "").trim() || undefined,
    guestNames,
  };

  const household = await createHousehold(input);
  revalidatePath("/admin");
  redirect(`/admin/households/${household.id}`);
}

export async function updateHouseholdAction(
  householdId: string,
  _prevState: FormState,
  formData: FormData
): Promise<FormState> {
  const name = String(formData.get("name") ?? "").trim();
  if (!name) return { error: "Household name is required." };

  const input: HouseholdUpdateInput = {
    name,
    email: String(formData.get("email") ?? "").trim() || undefined,
    phone: String(formData.get("phone") ?? "").trim() || undefined,
    day1Access: accessLevel(formData, "day1Access"),
    day2Access: accessLevel(formData, "day2Access"),
    notes: String(formData.get("notes") ?? "").trim() || undefined,
  };

  await updateHousehold(householdId, input);
  revalidatePath("/admin");
  revalidatePath(`/admin/households/${householdId}`);
  return {};
}

export async function deleteHouseholdAction(householdId: string) {
  await deleteHousehold(householdId);
  revalidatePath("/admin");
  redirect("/admin");
}

export async function addGuestAction(householdId: string, formData: FormData) {
  const name = String(formData.get("name") ?? "").trim();
  if (!name) return;
  const isChild = formData.get("isChild") === "on";
  await addGuest(householdId, name, isChild);
  revalidatePath(`/admin/households/${householdId}`);
  revalidatePath("/admin");
}

export async function updateGuestAction(householdId: string, guestId: string, formData: FormData) {
  const name = String(formData.get("name") ?? "").trim();
  if (!name) return;
  const isChild = formData.get("isChild") === "on";
  await updateGuestName(guestId, name, isChild);
  revalidatePath(`/admin/households/${householdId}`);
  revalidatePath("/admin");
}

export async function deleteGuestAction(householdId: string, guestId: string) {
  await deleteGuest(guestId);
  revalidatePath(`/admin/households/${householdId}`);
  revalidatePath("/admin");
}

export async function regenerateInviteCodeAction(householdId: string) {
  await regenerateInviteCode(householdId);
  revalidatePath(`/admin/households/${householdId}`);
  revalidatePath("/admin");
}

export async function updateSettingsAction(_prevState: FormState, formData: FormData): Promise<FormState> {
  if (!(await isAdminAuthenticated())) return { error: "Unauthorized." };

  const day1Deadline = String(formData.get("day1Deadline") ?? "").trim();
  const day2Deadline = String(formData.get("day2Deadline") ?? "").trim();
  const day2TentativeDeadline = String(formData.get("day2TentativeDeadline") ?? "").trim();

  await setSetting(SETTING_KEYS.day1Deadline, day1Deadline ? new Date(day1Deadline).toISOString() : null);
  await setSetting(SETTING_KEYS.day2Deadline, day2Deadline ? new Date(day2Deadline).toISOString() : null);
  await setSetting(
    SETTING_KEYS.day2TentativeDeadline,
    day2TentativeDeadline ? new Date(day2TentativeDeadline).toISOString() : null
  );

  revalidatePath("/admin");
  revalidatePath("/admin/settings");
  return {};
}
