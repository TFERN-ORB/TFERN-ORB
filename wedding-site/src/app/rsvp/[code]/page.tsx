import { notFound } from "next/navigation";
import { getHouseholdByInviteCode, canEditDay2 } from "@/lib/rsvp-data";
import { RsvpForm } from "./rsvp-form";

export default async function HouseholdRsvpPage(props: PageProps<"/rsvp/[code]">) {
  const { code } = await props.params;
  const household = await getHouseholdByInviteCode(code);

  if (!household) notFound();

  const guests = household.guests.map((guest) => ({
    ...guest,
    day2Editable: canEditDay2(guest.day2Status, household),
  }));

  return (
    <main className="flex-1 px-6 py-16">
      <div className="mx-auto max-w-2xl">
        <RsvpForm household={{ ...household, guests }} />
      </div>
    </main>
  );
}
