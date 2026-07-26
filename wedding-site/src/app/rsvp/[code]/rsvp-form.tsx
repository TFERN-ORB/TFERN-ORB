"use client";

import { useState } from "react";
import { useActionState } from "react";
import { submitRsvpAction, type RsvpActionState } from "./actions";
import type { HouseholdRsvpDTO } from "@/lib/rsvp-data";

type GuestWithEditable = HouseholdRsvpDTO["guests"][number] & { day2Editable: boolean };
type Household = Omit<HouseholdRsvpDTO, "guests"> & { guests: GuestWithEditable[] };

type Answer = { day1Status?: string; day2Status?: string };

const initialState: RsvpActionState = { status: "idle" };

function dayLabel(access: Household["day1Access"], dayName: string, venue: string) {
  if (access === "EVENING") return `${dayName} evening reception — ${venue}`;
  return `${dayName} — ${venue}`;
}

function formatDeadline(date: Date | null) {
  if (!date) return null;
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" }).format(
    date
  );
}

export function RsvpForm({ household }: { household: Household }) {
  const [state, formAction, pending] = useActionState(submitRsvpAction, initialState);
  const [confirmed, setConfirmed] = useState(false);

  // Show the confirmation panel the moment the action settles as "success".
  // Adjusting state during render (rather than in an effect) avoids an extra
  // render pass — see https://react.dev/learn/you-might-not-need-an-effect
  const [handledState, setHandledState] = useState(state);
  if (state !== handledState) {
    setHandledState(state);
    if (state.status === "success" && !confirmed) setConfirmed(true);
  }

  const [answers, setAnswers] = useState<Record<string, Answer>>(() =>
    Object.fromEntries(
      household.guests.map((g) => [
        g.id,
        {
          day1Status: g.day1Status !== "PENDING" ? g.day1Status : undefined,
          day2Status: g.day2Status !== "PENDING" ? g.day2Status : undefined,
        },
      ])
    )
  );

  function setAnswer(guestId: string, patch: Answer) {
    setAnswers((prev) => ({ ...prev, [guestId]: { ...prev[guestId], ...patch } }));
  }

  if (confirmed) {
    return (
      <div className="rounded-2xl bg-cream-dark p-8 text-center">
        <h1 className="font-heading text-3xl">Thank you!</h1>
        <p className="mt-3 text-ink/70">
          Your RSVP has been recorded.{" "}
          {state.emailSent
            ? "We've sent a confirmation email with a summary of your answers."
            : "We couldn't send a confirmation email — please make sure your email address is correct."}
        </p>
        <ul className="mx-auto mt-6 max-w-sm space-y-2 text-left">
          {household.guests.map((guest) => (
            <li key={guest.id} className="rounded-lg bg-cream p-3">
              <p className="font-medium">{guest.name}</p>
              {household.day1Access !== "NONE" && (
                <p className="text-sm text-ink/60">
                  Day 1: {statusLabel(answers[guest.id]?.day1Status)}
                </p>
              )}
              {household.day2Access !== "NONE" && (
                <p className="text-sm text-ink/60">
                  Day 2: {statusLabel(answers[guest.id]?.day2Status)}
                </p>
              )}
            </li>
          ))}
        </ul>
        <button
          onClick={() => setConfirmed(false)}
          className="mt-6 rounded-full border border-sage px-6 py-2 text-sage-dark hover:bg-sage/10 transition-colors"
        >
          Make further changes
        </button>
      </div>
    );
  }

  const day1Deadline = formatDeadline(household.day1Deadline);
  const day2TentativeDeadline = formatDeadline(household.day2TentativeDeadline);

  return (
    <form action={formAction} className="space-y-10">
      <input type="hidden" name="inviteCode" value={household.inviteCode} />

      <div>
        <h1 className="font-heading text-3xl">Hi {household.name}</h1>
        <p className="mt-2 text-ink/70">Let us know who&rsquo;s able to join us.</p>
      </div>

      {household.day1Access !== "NONE" && (
        <section>
          <h2 className="font-heading text-xl">{dayLabel(household.day1Access, "Day 1", "Hazel Gap Barn")}</h2>
          {household.day1Locked && (
            <p className="mt-1 text-sm text-terracotta-dark">
              The RSVP deadline for Day 1{day1Deadline ? ` (${day1Deadline})` : ""} has passed —
              contact Tom &amp; Rachel directly if you need to change your answer.
            </p>
          )}
          <div className="mt-4 space-y-4">
            {household.guests.map((guest) => (
              <fieldset key={guest.id} disabled={household.day1Locked} className="rounded-xl border border-ink/10 p-4">
                <legend className="px-1 font-medium">{guest.name}</legend>
                <div className="flex gap-4 text-sm">
                  {[
                    ["ATTENDING", "Attending"],
                    ["NOT_ATTENDING", "Not attending"],
                  ].map(([value, label]) => (
                    <label key={value} className="flex items-center gap-2">
                      <input
                        type="radio"
                        name={`guest_${guest.id}_day1Status`}
                        value={value}
                        checked={answers[guest.id]?.day1Status === value}
                        onChange={() => setAnswer(guest.id, { day1Status: value })}
                      />
                      {label}
                    </label>
                  ))}
                </div>
                {answers[guest.id]?.day1Status === "ATTENDING" && (
                  <input
                    type="text"
                    name={`guest_${guest.id}_day1Dietary`}
                    defaultValue={guest.day1Dietary}
                    placeholder="Dietary requirements (optional)"
                    className="mt-3 w-full rounded-lg border border-ink/20 px-3 py-2 text-sm"
                  />
                )}
              </fieldset>
            ))}
          </div>
        </section>
      )}

      {household.day2Access !== "NONE" && (
        <section>
          <h2 className="font-heading text-xl">{dayLabel(household.day2Access, "Day 2", "3 Trent Lane, Weston-on-Trent")}</h2>
          <p className="mt-1 text-sm text-ink/60">
            Not sure yet? Choose &ldquo;Tentative&rdquo; and let us know by {day2TentativeDeadline} and we&rsquo;ll
            keep a place for you.
          </p>
          <div className="mt-4 space-y-4">
            {household.guests.map((guest) => (
              <fieldset
                key={guest.id}
                disabled={!guest.day2Editable}
                className="rounded-xl border border-ink/10 p-4"
              >
                <legend className="px-1 font-medium">{guest.name}</legend>
                {!guest.day2Editable && (
                  <p className="text-xs text-terracotta-dark">
                    The deadline to change this answer has passed.
                  </p>
                )}
                <div className="flex flex-wrap gap-4 text-sm">
                  {[
                    ["ATTENDING", "Attending"],
                    ["NOT_ATTENDING", "Not attending"],
                    ["TENTATIVE", "Tentative"],
                  ].map(([value, label]) => (
                    <label key={value} className="flex items-center gap-2">
                      <input
                        type="radio"
                        name={`guest_${guest.id}_day2Status`}
                        value={value}
                        checked={answers[guest.id]?.day2Status === value}
                        onChange={() => setAnswer(guest.id, { day2Status: value })}
                      />
                      {label}
                    </label>
                  ))}
                </div>
                {answers[guest.id]?.day2Status === "ATTENDING" && (
                  <input
                    type="text"
                    name={`guest_${guest.id}_day2Dietary`}
                    defaultValue={guest.day2Dietary}
                    placeholder="Dietary requirements (optional)"
                    className="mt-3 w-full rounded-lg border border-ink/20 px-3 py-2 text-sm"
                  />
                )}
              </fieldset>
            ))}
          </div>
        </section>
      )}

      <section>
        <label className="block font-medium">Email address</label>
        <p className="text-sm text-ink/60">So we can send your confirmation and any updates.</p>
        <input
          type="email"
          name="email"
          defaultValue={household.email ?? ""}
          required
          className="mt-2 w-full rounded-lg border border-ink/20 px-3 py-2"
        />
      </section>

      <section>
        <label className="block font-medium">Song request</label>
        <p className="text-sm text-ink/60">Optional — one per household.</p>
        <input
          type="text"
          name="songRequest"
          defaultValue={household.songRequest}
          className="mt-2 w-full rounded-lg border border-ink/20 px-3 py-2"
        />
      </section>

      {state.status === "error" && <p className="text-sm text-terracotta-dark">{state.error}</p>}

      <button
        type="submit"
        disabled={pending}
        className="w-full rounded-full bg-terracotta px-6 py-3 font-medium text-cream hover:bg-terracotta-dark transition-colors disabled:opacity-60"
      >
        {pending ? "Submitting…" : "Submit RSVP"}
      </button>
    </form>
  );
}

function statusLabel(status: string | undefined) {
  switch (status) {
    case "ATTENDING":
      return "Attending";
    case "NOT_ATTENDING":
      return "Not attending";
    case "TENTATIVE":
      return "Tentative";
    default:
      return "No response";
  }
}
