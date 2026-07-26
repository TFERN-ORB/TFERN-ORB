"use client";

import { useActionState } from "react";
import type { FormState } from "../actions";
import type { AccessLevel } from "@/generated/prisma/enums";

type Initial = {
  name?: string;
  email?: string;
  phone?: string;
  day1Access?: AccessLevel;
  day2Access?: AccessLevel;
  notes?: string;
};

const initialState: FormState = {};

function AccessSelect({ name, defaultValue }: { name: string; defaultValue: AccessLevel }) {
  return (
    <select name={name} defaultValue={defaultValue} className="rounded-lg border border-ink/20 px-3 py-2">
      <option value="NONE">No access</option>
      <option value="FULL">Full day</option>
      <option value="EVENING">Evening only</option>
    </select>
  );
}

export function HouseholdForm({
  action,
  initial,
  includeGuestNames,
  submitLabel,
}: {
  action: (prevState: FormState, formData: FormData) => Promise<FormState>;
  initial?: Initial;
  includeGuestNames?: boolean;
  submitLabel: string;
}) {
  const [state, formAction, pending] = useActionState(action, initialState);

  return (
    <form action={formAction} className="space-y-5">
      <div>
        <label className="block text-sm font-medium">Household name</label>
        <input
          type="text"
          name="name"
          defaultValue={initial?.name}
          required
          className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="block text-sm font-medium">Email</label>
          <input
            type="email"
            name="email"
            defaultValue={initial?.email}
            className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
          />
        </div>
        <div>
          <label className="block text-sm font-medium">Phone</label>
          <input
            type="text"
            name="phone"
            defaultValue={initial?.phone}
            className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
          />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="block text-sm font-medium">Day 1 access</label>
          <div className="mt-1">
            <AccessSelect name="day1Access" defaultValue={initial?.day1Access ?? "NONE"} />
          </div>
        </div>
        <div>
          <label className="block text-sm font-medium">Day 2 access</label>
          <div className="mt-1">
            <AccessSelect name="day2Access" defaultValue={initial?.day2Access ?? "NONE"} />
          </div>
        </div>
      </div>

      {includeGuestNames && (
        <div>
          <label className="block text-sm font-medium">Guests (one name per line)</label>
          <textarea
            name="guestNames"
            rows={4}
            placeholder={"Jane Smith\nJohn Smith"}
            className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
          />
        </div>
      )}

      <div>
        <label className="block text-sm font-medium">Notes</label>
        <textarea
          name="notes"
          rows={2}
          defaultValue={initial?.notes}
          className="mt-1 w-full rounded-lg border border-ink/20 px-3 py-2"
        />
      </div>

      {state?.error && <p className="text-sm text-terracotta-dark">{state.error}</p>}

      <button
        type="submit"
        disabled={pending}
        className="rounded-full bg-sage px-6 py-2 font-medium text-cream hover:bg-sage-dark transition-colors disabled:opacity-60"
      >
        {pending ? "Saving…" : submitLabel}
      </button>
    </form>
  );
}
