import Link from "next/link";
import { redirect } from "next/navigation";
import { isAdminAuthenticated } from "@/lib/auth";
import { logoutAction } from "./actions";

export default async function AdminLayout({ children }: { children: React.ReactNode }) {
  const authed = await isAdminAuthenticated();
  if (!authed) redirect("/admin/login");

  return (
    <div className="flex-1">
      <header className="border-b border-ink/10 bg-cream-dark/60">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <nav className="flex gap-6 font-medium">
            <Link href="/admin">Dashboard</Link>
            <Link href="/admin/households/new">Add household</Link>
            <Link href="/admin/settings">Settings</Link>
          </nav>
          <form action={logoutAction}>
            <button type="submit" className="text-sm text-ink/60 hover:text-ink">
              Sign out
            </button>
          </form>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">{children}</main>
    </div>
  );
}
