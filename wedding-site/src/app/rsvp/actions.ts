"use server";

import { redirect } from "next/navigation";
import { db } from "@/lib/db";

export async function lookupInviteCodeAction(_prevState: unknown, formData: FormData) {
  const raw = String(formData.get("code") ?? "").trim();
  const code = raw
    .toLowerCase()
    .replace(/\s+/g, "-");

  if (!code) {
    return { error: "Please enter your invite code." };
  }

  const household = await db.household.findUnique({ where: { inviteCode: code } });
  if (!household) {
    return { error: "We couldn't find that invite code — please double check it and try again." };
  }

  redirect(`/rsvp/${household.inviteCode}`);
}
