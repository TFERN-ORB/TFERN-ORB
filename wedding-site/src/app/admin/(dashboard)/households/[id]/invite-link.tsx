"use client";

import { useState } from "react";

export function InviteLink({ inviteCode }: { inviteCode: string }) {
  const [copied, setCopied] = useState(false);
  const url = typeof window !== "undefined" ? `${window.location.origin}/rsvp/${inviteCode}` : `/rsvp/${inviteCode}`;

  async function copy() {
    await navigator.clipboard.writeText(url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="mt-2 flex items-center gap-2 text-sm">
      <code className="rounded bg-cream-dark px-2 py-1">{url}</code>
      <button type="button" onClick={copy} className="text-sage-dark underline">
        {copied ? "Copied!" : "Copy link"}
      </button>
    </div>
  );
}
