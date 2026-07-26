"use client";

import { useActionState } from "react";
import { updateSettingsAction } from "../actions";
import type { FormState } from "../actions";

const initialState: FormState = {};

function toInputValue(date: Date | null) {
  if (!date) return "";
  return date.toISOString().slice(0, 10);
}

export function SettingsForm({
  day1Deadline,
  day2Deadline,
  day2TentativeDeadline,
}: {
  day1Deadline: Date | null;
  day2Deadline: Date | null;
  day2TentativeDeadline: Date;
}) {
  const [state, formAction, pending] = useActionState(updateSettingsAction, initialState);

  return (
    <form action={formAction} className="max-w-md space-y-5">
      <div>
        <label className="block text-sm font-medium">Day 1 RSVP deadline</label>
        <p className="text-xs text-ink/50">Leave blank while this is still TBC.</p>
        <input
          type="date"
          name="day1Deadline"
          defaultValue={toInputValue(day1Deadline)}
          className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
        />
      </div>
      <div>
        <label className="block text-sm font-medium">Day 2 RSVP deadline</label>
        <p className="text-xs text-ink/50">Leave blank while this is still TBC.</p>
        <input
          type="date"
          name="day2Deadline"
          defaultValue={toInputValue(day2Deadline)}
          className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
        />
      </div>
      <div>
        <label className="block text-sm font-medium">Day 2 tentative-conversion deadline</label>
        <p className="text-xs text-ink/50">
          Guests who say &ldquo;tentative&rdquo; for Day 2 must confirm by this date. Defaults to 1 April 2027.
        </p>
        <input
          type="date"
          name="day2TentativeDeadline"
          defaultValue={toInputValue(day2TentativeDeadline)}
          className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
        />
      </div>

      {state?.error && <p className="text-sm text-terracotta-dark">{state.error}</p>}

      <button
        type="submit"
        disabled={pending}
        className="rounded-full bg-sage px-6 py-2 font-medium text-cream hover:bg-sage-dark transition-colors disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save settings"}
      </button>
    </form>
  );
}
