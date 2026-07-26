import { NextResponse } from "next/server";
import { isAdminAuthenticated } from "@/lib/auth";
import { listHouseholdsWithGuests } from "@/lib/admin-data";
import { householdsToCsv } from "@/lib/csv";

export async function GET() {
  if (!(await isAdminAuthenticated())) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const households = await listHouseholdsWithGuests();
  const csv = householdsToCsv(households);

  return new NextResponse(csv, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="rsvp-export-${new Date().toISOString().slice(0, 10)}.csv"`,
    },
  });
}
