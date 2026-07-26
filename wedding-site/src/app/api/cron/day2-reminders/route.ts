import { NextRequest, NextResponse } from "next/server";
import { sendDay2TentativeReminders } from "@/lib/reminders";

function isAuthorized(request: NextRequest) {
  const secret = process.env.CRON_SECRET;
  if (!secret) return false;
  const header = request.headers.get("authorization");
  return header === `Bearer ${secret}`;
}

export async function POST(request: NextRequest) {
  if (!isAuthorized(request)) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const result = await sendDay2TentativeReminders();
  return NextResponse.json(result);
}

export async function GET(request: NextRequest) {
  return POST(request);
}
