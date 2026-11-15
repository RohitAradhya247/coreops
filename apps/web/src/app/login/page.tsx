import { safeNext } from "@/lib/pages";

import { LoginForm } from "./login-form";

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
    <main id="main" className="mx-auto w-full max-w-sm p-8">
      <h1 className="text-2xl font-semibold">Sign in to CoreOps</h1>
      {notice && (
        <p role="status" className="mt-4">
          {notice}
        </p>
      )}
      <LoginForm next={next} />
    </main>
  );
}
