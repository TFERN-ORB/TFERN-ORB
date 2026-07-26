import { WEDDING } from "@/lib/wedding-info";
import type { HouseholdRsvpDTO } from "@/lib/rsvp-data";

const STATUS_LABEL: Record<string, string> = {
  ATTENDING: "Attending",
  NOT_ATTENDING: "Not attending",
  TENTATIVE: "Tentative — will confirm by 1 April 2027",
  PENDING: "No response yet",
};

function guestLines(household: HouseholdRsvpDTO): string[] {
  const lines: string[] = [];
  for (const guest of household.guests) {
    if (household.day1Access !== "NONE") {
      lines.push(`${guest.name} — Day 1: ${STATUS_LABEL[guest.day1Status]}`);
    }
    if (household.day2Access !== "NONE") {
      lines.push(`${guest.name} — Day 2: ${STATUS_LABEL[guest.day2Status]}`);
    }
  }
  return lines;
}

export function confirmationEmail(household: HouseholdRsvpDTO) {
  const lines = guestLines(household);
  const subject = `RSVP received — ${WEDDING.coupleNames}'s wedding`;

  const text = [
    `Thanks ${household.name}! Here's what we've got recorded:`,
    "",
    ...lines,
    "",
    household.songRequest ? `Song request: ${household.songRequest}` : "",
    "",
    "You can change your answers any time before the deadline by revisiting your invite link.",
  ]
    .filter(Boolean)
    .join("\n");

  const html = `
    <div style="font-family: Georgia, 'Times New Roman', serif; max-width: 480px; margin: 0 auto; color: #3f3a34;">
      <h1 style="font-size: 22px;">Thanks, ${escapeHtml(household.name)}!</h1>
      <p>Here's what we've got recorded for your RSVP:</p>
      <ul style="padding-left: 20px; line-height: 1.6;">
        ${lines.map((l) => `<li>${escapeHtml(l)}</li>`).join("")}
      </ul>
      ${
        household.songRequest
          ? `<p><strong>Song request:</strong> ${escapeHtml(household.songRequest)}</p>`
          : ""
      }
      <p>You can change your answers any time before the deadline by revisiting your invite link.</p>
      <p style="margin-top: 32px;">With love,<br/>${WEDDING.coupleNames}</p>
    </div>
  `;

  return { subject, text, html };
}

export function day2TentativeReminderEmail(guestName: string, householdName: string) {
  const subject = `Reminder: Day 2 RSVP for ${WEDDING.coupleNames}'s wedding`;
  const text = `Hi ${householdName},\n\nYou let us know ${guestName} is tentative for Day 2 of our wedding. We'd love a final yes or no by 1 April 2027 so we can plan numbers. Please revisit your invite link to update your answer.\n\nThank you!\n${WEDDING.coupleNames}`;
  const html = `
    <div style="font-family: Georgia, 'Times New Roman', serif; max-width: 480px; margin: 0 auto; color: #3f3a34;">
      <h1 style="font-size: 22px;">A quick nudge about Day 2</h1>
      <p>Hi ${escapeHtml(householdName)},</p>
      <p>You let us know <strong>${escapeHtml(
        guestName
      )}</strong> is tentative for Day 2 of our wedding. We'd love a final yes or no by <strong>1 April 2027</strong> so we can plan numbers.</p>
      <p>Please revisit your invite link to update your answer.</p>
      <p style="margin-top: 32px;">Thank you!<br/>${WEDDING.coupleNames}</p>
    </div>
  `;
  return { subject, text, html };
}

function escapeHtml(input: string) {
  return input
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
