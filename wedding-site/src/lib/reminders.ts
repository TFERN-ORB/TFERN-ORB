import "server-only";

import { db } from "@/lib/db";
import { getEventSettings, isPast } from "@/lib/settings";
import { sendEmail } from "@/lib/email";
import { day2TentativeReminderEmail } from "@/lib/email-templates";

const REMINDER_WINDOW_DAYS = 30;
const RESEND_AFTER_DAYS = 14;

/** Finds guests still TENTATIVE for Day 2 whose personal deadline
 * (the shared 1 Apr 2027 tentative-conversion deadline) is within
 * REMINDER_WINDOW_DAYS, and emails their household a nudge — unless a
 * reminder already went out in the last RESEND_AFTER_DAYS. */
export async function sendDay2TentativeReminders(): Promise<{ sent: number; skipped: number }> {
  const settings = await getEventSettings();
  if (isPast(settings.day2TentativeDeadline)) {
    return { sent: 0, skipped: 0 };
  }

  const msUntilDeadline = settings.day2TentativeDeadline.getTime() - Date.now();
  const daysUntilDeadline = msUntilDeadline / (1000 * 60 * 60 * 24);
  if (daysUntilDeadline > REMINDER_WINDOW_DAYS) {
    return { sent: 0, skipped: 0 };
  }

  const guests = await db.guest.findMany({
    where: { day2Status: "TENTATIVE" },
    include: { household: true },
  });

  let sent = 0;
  let skipped = 0;

  for (const guest of guests) {
    if (!guest.household.email) {
      skipped++;
      continue;
    }
    if (guest.day2ReminderSentAt) {
      const daysSinceLastReminder =
        (Date.now() - guest.day2ReminderSentAt.getTime()) / (1000 * 60 * 60 * 24);
      if (daysSinceLastReminder < RESEND_AFTER_DAYS) {
        skipped++;
        continue;
      }
    }

    const { subject, text, html } = day2TentativeReminderEmail(guest.name, guest.household.name);
    const result = await sendEmail({ to: guest.household.email, subject, text, html });
    if (result.sent) {
      await db.guest.update({ where: { id: guest.id }, data: { day2ReminderSentAt: new Date() } });
      sent++;
    } else {
      skipped++;
    }
  }

  return { sent, skipped };
}
