"use server";

import { submitRsvp, getHouseholdByInviteCode, canEditDay2, type RsvpGuestInput } from "@/lib/rsvp-data";
import { sendEmail } from "@/lib/email";
import { confirmationEmail } from "@/lib/email-templates";

export type RsvpActionState = {
  status: "idle" | "error" | "success";
  error?: string;
  emailSent?: boolean;
};

const DAY1_STATUSES = new Set(["ATTENDING", "NOT_ATTENDING"]);
const DAY2_STATUSES = new Set(["ATTENDING", "NOT_ATTENDING", "TENTATIVE"]);

export async function submitRsvpAction(
  _prevState: RsvpActionState,
  formData: FormData
): Promise<RsvpActionState> {
  const inviteCode = String(formData.get("inviteCode") ?? "");
  if (!inviteCode) return { status: "error", error: "Missing invite code." };

  const household = await getHouseholdByInviteCode(inviteCode);
  if (!household) return { status: "error", error: "We couldn't find that invite." };

  const email = String(formData.get("email") ?? "").trim();
  if (!email) {
    return { status: "error", error: "Please add an email address so we can confirm your RSVP." };
  }

  const guests: RsvpGuestInput[] = household.guests.map((guest) => {
    const day1Raw = formData.get(`guest_${guest.id}_day1Status`);
    const day2Raw = formData.get(`guest_${guest.id}_day2Status`);

    const input: RsvpGuestInput = { guestId: guest.id };

    if (household.day1Access !== "NONE" && typeof day1Raw === "string" && DAY1_STATUSES.has(day1Raw)) {
      input.day1Status = day1Raw as RsvpGuestInput["day1Status"];
      input.day1Dietary = String(formData.get(`guest_${guest.id}_day1Dietary`) ?? "").trim();
    }

    if (
      household.day2Access !== "NONE" &&
      canEditDay2(guest.day2Status, household) &&
      typeof day2Raw === "string" &&
      DAY2_STATUSES.has(day2Raw)
    ) {
      input.day2Status = day2Raw as RsvpGuestInput["day2Status"];
      input.day2Dietary = String(formData.get(`guest_${guest.id}_day2Dietary`) ?? "").trim();
    }

    return input;
  });

  const songRequest = String(formData.get("songRequest") ?? "").trim();

  const result = await submitRsvp({ inviteCode, email, songRequest, guests });
  if (!result.ok) {
    return { status: "error", error: result.error };
  }

  const { subject, text, html } = confirmationEmail(result.household);
  const emailResult = await sendEmail({ to: email, subject, text, html });

  return { status: "success", emailSent: emailResult.sent };
}
