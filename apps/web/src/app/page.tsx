import { redirect } from "next/navigation";

import { landingPath } from "@/lib/pages";
import { getSession } from "@/server/auth";

/** `/` sends each role to the first dashboard it can open. */
export default async function Home() {
  const session = await getSession();
  const path = landingPath(session.me.permissions);
  if (path) redirect(path);
  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-4xl font-semibold text-ink">No dashboards for this role</h1>
      <p className="mt-2">Your role ({session.me.role}) can&apos;t open any dashboard yet.</p>
    </main>
  );
}
