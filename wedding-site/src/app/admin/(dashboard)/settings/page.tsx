import { getEventSettings } from "@/lib/settings";
import { SettingsForm } from "./settings-form";

export default async function AdminSettingsPage() {
  const settings = await getEventSettings();

  return (
    <div>
      <h1 className="font-heading text-2xl">Settings</h1>
      <div className="mt-6">
        <SettingsForm
          day1Deadline={settings.day1Deadline}
          day2Deadline={settings.day2Deadline}
          day2TentativeDeadline={settings.day2TentativeDeadline}
        />
      </div>
    </div>
  );
}
