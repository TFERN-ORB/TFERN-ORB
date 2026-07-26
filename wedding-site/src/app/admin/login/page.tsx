"use client";

import { useActionState } from "react";
import { loginAction, type LoginState } from "./actions";

const initialState: LoginState = {};

export default function AdminLoginPage() {
  const [state, formAction, pending] = useActionState(loginAction, initialState);

  return (
    <main className="flex-1 flex items-center justify-center px-6 py-20">
      <form action={formAction} className="w-full max-w-sm space-y-4 rounded-2xl border border-ink/10 p-8">
        <h1 className="font-heading text-2xl">Admin sign in</h1>
        <input
          type="password"
          name="password"
          placeholder="Password"
          required
          autoFocus
          className="w-full rounded-lg border border-ink/20 px-3 py-2"
        />
        {state?.error && <p className="text-sm text-terracotta-dark">{state.error}</p>}
        <button
          type="submit"
          disabled={pending}
          className="w-full rounded-full bg-sage px-6 py-2 font-medium text-cream hover:bg-sage-dark transition-colors disabled:opacity-60"
        >
          {pending ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
