import type { Metadata } from "next";

import { safeNext } from "@/lib/pages";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

const NOTICES: Record<string, string> = {
  expired: "Your session ended after 30 minutes. Sign in again to return to the same view.",
  signed_out: "You've signed out.",
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const reason = typeof params.reason === "string" ? params.reason : null;
  const next = safeNext(typeof params.next === "string" ? params.next : null);
  const notice = reason ? (NOTICES[reason] ?? null) : null;
  return (
    <main
      id="main"
      tabIndex={-1}
      className="flex flex-1 items-start justify-center px-4 py-16 sm:py-24"
    >
      <div className="w-full max-w-sm">
        <p className="text-lg font-semibold tracking-tight text-ink">CoreOps</p>
        <h1 className="mt-8 text-3xl font-semibold tracking-tight text-ink">Sign in</h1>
        <p className="mt-2 text-ink-secondary">
          Sales, delivery, satisfaction and seller dashboards for the operations team.
        </p>
        {notice && (
          <p
            role="status"
            className={`mt-6 rounded-md px-4 py-3 ${
              reason === "expired"
                ? "bg-caution-wash text-caution-text"
                : "bg-brand-wash text-brand-strong"
            }`}
          >
            {notice}
          </p>
        )}
        <LoginForm next={next} />
      </div>
    </main>
  );
}
