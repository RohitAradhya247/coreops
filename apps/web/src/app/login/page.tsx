import type { Metadata } from "next";

import { ContourArt } from "@/components/brand/contour-art";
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
    <main id="main" tabIndex={-1} className="grid flex-1 lg:grid-cols-[1.1fr_1fr]">
      <div className="relative isolate flex min-h-48 flex-col justify-end overflow-hidden bg-hero p-8 sm:p-12 lg:min-h-dvh lg:p-16">
        <ContourArt />
        <div className="relative max-w-md">
          <p className="text-2xl font-semibold tracking-tight text-hero-ink">CoreOps</p>
          <p className="mt-3 text-lg text-hero-ink-muted lg:text-xl">
            Sales, delivery, satisfaction and seller dashboards for the operations team.
          </p>
        </div>
      </div>
      <div className="flex items-center justify-center px-6 py-12 sm:px-12">
        <div className="w-full max-w-sm">
          <h1 className="text-4xl font-semibold text-ink">Sign in</h1>
          {notice && (
            <p
              role="status"
              className={`mt-6 rounded-control border-l-2 px-4 py-3 ${
                reason === "expired"
                  ? "border-caution bg-caution-wash text-caution-text"
                  : "border-primary bg-brand-wash text-brand-strong"
              }`}
            >
              {notice}
            </p>
          )}
          <LoginForm next={next} />
          <p className="mt-10 text-xs text-ink-muted">
            Data: Olist Brazilian E-Commerce Public Dataset, CC BY-NC-SA 4.0.
          </p>
        </div>
      </div>
    </main>
  );
}
