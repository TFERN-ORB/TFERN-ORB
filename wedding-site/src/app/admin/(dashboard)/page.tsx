import Link from "next/link";
import { listHouseholdsWithGuests } from "@/lib/admin-data";
import { getEventSettings } from "@/lib/settings";
import { tierLabel } from "@/lib/tier";

const STATUS_ICON: Record<string, string> = {
  ATTENDING: "✅",
  NOT_ATTENDING: "❌",
  TENTATIVE: "❔",
  PENDING: "—",
};

function formatDate(date: Date | null) {
  if (!date) return null;
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" }).format(
    date
  );
}

export default async function AdminDashboardPage() {
  const [households, settings] = await Promise.all([
    listHouseholdsWithGuests(),
    getEventSettings(),
  ]);

  const totalGuests = households.reduce((sum, h) => sum + h.guests.length, 0);

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <h1 className="font-heading text-3xl">RSVP tracking</h1>
        <a
          href="/api/admin/export"
          className="rounded-full border border-sage px-4 py-2 text-sm font-medium text-sage-dark hover:bg-sage/10"
        >
          Export CSV
        </a>
      </div>

      {!settings.day1Deadline && (
        <div className="rounded-lg bg-terracotta/10 px-4 py-3 text-sm text-terracotta-dark">
          ⚠ Day 1 RSVP deadline hasn&rsquo;t been set yet.{" "}
          <Link href="/admin/settings" className="underline">
            Set it in Settings
          </Link>
          .
        </div>
      )}

      <p className="text-sm text-ink/60">
        {households.length} household{households.length === 1 ? "" : "s"} · {totalGuests} guest
        {totalGuests === 1 ? "" : "s"}
      </p>

      <div className="overflow-x-auto rounded-2xl border border-ink/10">
        <table className="w-full text-left text-sm">
          <thead className="bg-cream-dark/60">
            <tr>
              <th className="px-4 py-3">Household</th>
              <th className="px-4 py-3">Tier</th>
              <th className="px-4 py-3">Guests</th>
              <th className="px-4 py-3">Day 1</th>
              <th className="px-4 py-3">Day 2</th>
              <th className="px-4 py-3">Song request</th>
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody>
            {households.map((h) => (
              <tr key={h.id} className="border-t border-ink/10 align-top">
                <td className="px-4 py-3">
                  <p className="font-medium">{h.name}</p>
                  <p className="text-xs text-ink/50">{h.email || "no email on file"}</p>
                  <p className="text-xs text-ink/50">code: {h.inviteCode}</p>
                </td>
                <td className="px-4 py-3">{tierLabel(h.day1Access, h.day2Access)}</td>
                <td className="px-4 py-3">
                  <ul className="space-y-1">
                    {h.guests.map((g) => (
                      <li key={g.id}>{g.name}</li>
                    ))}
                  </ul>
                </td>
                <td className="px-4 py-3">
                  {h.day1Access === "NONE" ? (
                    <span className="text-ink/30">n/a</span>
                  ) : (
                    <ul className="space-y-1">
                      {h.guests.map((g) => (
                        <li key={g.id}>
                          {STATUS_ICON[g.day1Status]}{" "}
                          {g.day1Dietary && <span className="text-xs text-ink/50">({g.day1Dietary})</span>}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td className="px-4 py-3">
                  {h.day2Access === "NONE" ? (
                    <span className="text-ink/30">n/a</span>
                  ) : (
                    <ul className="space-y-1">
                      {h.guests.map((g) => (
                        <li key={g.id}>
                          {STATUS_ICON[g.day2Status]}{" "}
                          {g.day2Dietary && <span className="text-xs text-ink/50">({g.day2Dietary})</span>}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td className="px-4 py-3">{h.songRequest || <span className="text-ink/30">—</span>}</td>
                <td className="px-4 py-3">
                  <Link href={`/admin/households/${h.id}`} className="text-sage-dark underline">
                    Manage
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="text-xs text-ink/50">
        Day 1 deadline: {formatDate(settings.day1Deadline) ?? "not set (TBC)"} · Day 2 deadline:{" "}
        {formatDate(settings.day2Deadline) ?? "not set (TBC)"} · Day 2 tentative-conversion deadline:{" "}
        {formatDate(settings.day2TentativeDeadline)}
      </div>
    </div>
  );
}
