import Link from "next/link";

import { pageForPath, pagesFor } from "@/lib/pages";
import { getSession } from "@/server/auth";
import { currentPath } from "@/server/session";

/** Rendered with HTTP 403 when a page's guard calls forbidden(). */
export default async function Forbidden() {
  const session = await getSession();
  const path = (await currentPath())?.split("?")[0] ?? "";
  const page = pageForPath(path);
  const allowed = pagesFor(session.me.permissions);
  return (
    <section aria-labelledby="forbidden-title" className="max-w-prose">
      <h1 id="forbidden-title" className="text-3xl font-semibold tracking-tight text-ink">
        {page ? `You can't open ${page.title}` : "You can't open this page"}
      </h1>
      <p className="mt-3 text-lg text-ink-secondary">
        Your role ({session.me.role}) doesn&apos;t include this dashboard.
        {allowed.length > 0 ? " You can open:" : " Your role has no dashboards."}
      </p>
      {allowed.length > 0 && (
        <ul className="mt-3 list-disc pl-6">
          {allowed.map((p) => (
            <li key={p.id}>
              <Link href={p.path} className="text-brand-strong underline">
                {p.title}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
