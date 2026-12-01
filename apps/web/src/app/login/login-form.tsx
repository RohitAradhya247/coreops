"use client";

import { useActionState } from "react";

import { login, type LoginState } from "./actions";

const INITIAL: LoginState = { error: null, email: "" };

const FIELD =
  "h-11 rounded-control border border-control bg-surface px-3 text-base text-ink aria-invalid:border-negative";

export function LoginForm({ next }: { next: string | null }) {
  const [state, action, pending] = useActionState(login, INITIAL);
  const invalid = state.error !== null;
  return (
    <form action={action} className="mt-8 flex flex-col gap-5" noValidate>
      {next && <input type="hidden" name="next" value={next} />}
      <div className="flex flex-col gap-1.5">
        <label htmlFor="email" className="font-medium text-ink">
          Email
        </label>
        <input
          id="email"
          name="email"
          type="email"
          autoComplete="username"
          required
          defaultValue={state.email}
          aria-invalid={invalid || undefined}
          aria-describedby={invalid ? "login-error" : undefined}
          className={FIELD}
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="password" className="font-medium text-ink">
          Password
        </label>
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          aria-invalid={invalid || undefined}
          aria-describedby={invalid ? "login-error" : undefined}
          className={FIELD}
        />
      </div>
      {state.error && (
        <p
          id="login-error"
          role="alert"
          className="rounded-control border-l-2 border-negative bg-negative-wash px-4 py-3 text-negative-text"
        >
          {state.error}
        </p>
      )}
      <button
        type="submit"
        disabled={pending}
        className="h-11 rounded-control bg-brand font-semibold text-on-brand hover:bg-brand-strong hover:text-surface disabled:opacity-70"
      >
        {pending ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
