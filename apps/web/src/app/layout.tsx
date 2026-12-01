import type { Metadata } from "next";
import localFont from "next/font/local";
import { cookies, headers } from "next/headers";
import type { ReactNode } from "react";

import { THEME_COOKIE, parseThemeChoice, tokenStylesheet } from "@/lib/theme/tokens";

import "./globals.css";

// Self-hosted from @fontsource-variable/instrument-sans (exact version, SIL OFL 1.1): no font
// download at build or run time.
const instrumentSans = localFont({
  src: "../../node_modules/@fontsource-variable/instrument-sans/files/instrument-sans-latin-wght-normal.woff2",
  variable: "--font-instrument",
  weight: "400 700",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "CoreOps", template: "%s · CoreOps" },
  description: "Operations dashboards for an e-commerce company (Olist data, CC BY-NC-SA 4.0)",
};

export default async function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  const choice = parseThemeChoice((await cookies()).get(THEME_COOKIE)?.value);
  return (
    <html
      lang="en"
      className={`${instrumentSans.variable} h-full antialiased`}
      data-theme={choice === "system" ? undefined : choice}
    >
      <head>
        {/* The design tokens, light and dark. A nonce'd style element, so the CSP is unchanged. */}
        <style nonce={nonce} dangerouslySetInnerHTML={{ __html: tokenStylesheet() }} />
      </head>
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="sr-only z-50 rounded-control bg-surface px-4 py-2 text-ink focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
        >
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
