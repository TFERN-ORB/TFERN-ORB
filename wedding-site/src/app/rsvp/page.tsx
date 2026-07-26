"use client";

import { useActionState } from "react";
import Link from "next/link";
import { lookupInviteCodeAction } from "./actions";

const initialState = { error: undefined as string | undefined };

export default function RsvpEntryPage() {
  const [state, formAction, pending] = useActionState(lookupInviteCodeAction, initialState);

  return (
    <main className="flex-1 flex items-center justify-center px-6 py-20">
      <div className="w-full max-w-md text-center">
        <h1 className="font-heading text-3xl">Find your invite</h1>
        <p className="mt-3 text-ink/70">
          Enter the invite code from your invitation to see your RSVP details.
        </p>

        <form action={formAction} className="mt-8 flex flex-col gap-3">
          <input
            type="text"
            name="code"
            placeholder="e.g. smith-family-A1B2"
            autoComplete="off"
            autoCapitalize="off"
            className="rounded-lg border border-ink/20 bg-cream px-4 py-3 text-center text-lg tracking-wide focus:border-sage focus:outline-none"
            required
          />
          {state?.error && <p className="text-sm text-terracotta-dark">{state.error}</p>}
          <button
            type="submit"
            disabled={pending}
            className="rounded-full bg-sage px-6 py-3 font-medium text-cream hover:bg-sage-dark transition-colors disabled:opacity-60"
          >
            {pending ? "Looking up…" : "Continue"}
          </button>
        </form>

        <p className="mt-6 text-sm text-ink/50">
          Lost your invite? <Link href="/" className="underline">Get in touch with Tom &amp; Rachel</Link>.
        </p>
      </div>
    </main>
  );
}
