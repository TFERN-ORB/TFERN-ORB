import { createHouseholdAction } from "../../actions";
import { HouseholdForm } from "../household-form";

export default function NewHouseholdPage() {
  return (
    <div className="max-w-xl">
      <h1 className="font-heading text-2xl">Add household</h1>
      <p className="mt-1 text-sm text-ink/60">
        This generates a unique invite code and link for the household.
      </p>
      <div className="mt-6">
        <HouseholdForm action={createHouseholdAction} includeGuestNames submitLabel="Create household" />
      </div>
    </div>
  );
}
