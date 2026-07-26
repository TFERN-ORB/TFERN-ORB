import { notFound } from "next/navigation";
import { getHousehold } from "@/lib/admin-data";
import {
  updateHouseholdAction,
  deleteHouseholdAction,
  addGuestAction,
  updateGuestAction,
  deleteGuestAction,
  regenerateInviteCodeAction,
} from "../../actions";
import { HouseholdForm } from "../household-form";
import { InviteLink } from "./invite-link";

export default async function HouseholdDetailPage(props: PageProps<"/admin/households/[id]">) {
  const { id } = await props.params;
  const household = await getHousehold(id);
  if (!household) notFound();

  const boundUpdate = updateHouseholdAction.bind(null, household.id);
  const boundDelete = deleteHouseholdAction.bind(null, household.id);
  const boundAddGuest = addGuestAction.bind(null, household.id);
  const boundRegenerate = regenerateInviteCodeAction.bind(null, household.id);

  return (
    <div className="max-w-2xl space-y-10">
      <div>
        <h1 className="font-heading text-2xl">{household.name}</h1>
        <InviteLink inviteCode={household.inviteCode} />
        <form action={boundRegenerate} className="mt-2">
          <button type="submit" className="text-xs text-ink/50 underline">
            Regenerate invite code
          </button>
        </form>
      </div>

      <section>
        <h2 className="font-heading text-lg">Details</h2>
        <div className="mt-3">
          <HouseholdForm
            action={boundUpdate}
            initial={{
              name: household.name,
              email: household.email ?? undefined,
              phone: household.phone ?? undefined,
              day1Access: household.day1Access,
              day2Access: household.day2Access,
              notes: household.notes ?? undefined,
            }}
            submitLabel="Save changes"
          />
        </div>
      </section>

      <section>
        <h2 className="font-heading text-lg">Guests</h2>
        <ul className="mt-3 space-y-3">
          {household.guests.map((guest) => (
            <li key={guest.id} className="flex items-center gap-3 rounded-lg border border-ink/10 p-3">
              <form
                action={updateGuestAction.bind(null, household.id, guest.id)}
                className="flex flex-1 items-center gap-3"
              >
                <input
                  type="text"
                  name="name"
                  defaultValue={guest.name}
                  className="flex-1 rounded-lg border border-ink/20 px-3 py-1.5 text-sm"
                />
                <label className="flex items-center gap-1 text-xs text-ink/60">
                  <input type="checkbox" name="isChild" defaultChecked={guest.isChild} />
                  Child
                </label>
                <button type="submit" className="text-xs text-sage-dark underline">
                  Save
                </button>
              </form>
              <form action={deleteGuestAction.bind(null, household.id, guest.id)}>
                <button type="submit" className="text-xs text-terracotta-dark underline">
                  Remove
                </button>
              </form>
            </li>
          ))}
        </ul>

        <form action={boundAddGuest} className="mt-4 flex items-center gap-3">
          <input
            type="text"
            name="name"
            placeholder="New guest name"
            required
            className="flex-1 rounded-lg border border-ink/20 px-3 py-2 text-sm"
          />
          <label className="flex items-center gap-1 text-xs text-ink/60">
            <input type="checkbox" name="isChild" />
            Child
          </label>
          <button type="submit" className="rounded-full bg-sage px-4 py-2 text-sm text-cream">
            Add guest
          </button>
        </form>
      </section>

      <section className="border-t border-ink/10 pt-6">
        <form action={boundDelete}>
          <button type="submit" className="text-sm text-terracotta-dark underline">
            Delete household
          </button>
        </form>
      </section>
    </div>
  );
}
