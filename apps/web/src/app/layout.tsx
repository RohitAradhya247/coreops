import type { Metadata } from "next";
import localFont from "next/font/local";
import type { CSSProperties, ReactNode } from "react";

import { tokenCssVariables } from "@/lib/theme/tokens";

import "./globals.css";

// Self-hosted from the @fontsource-variable package: no font download at build or run time.
const sourceSans = localFont({
  src: "../../node_modules/@fontsource-variable/source-sans-3/files/source-sans-3-latin-wght-normal.woff2",
  variable: "--font-source-sans",
  weight: "200 900",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "CoreOps", template: "%s · CoreOps" },
  description: "Operations dashboards for an e-commerce company (Olist data, CC BY-NC-SA 4.0)",
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html
      lang="en"
      className={`${sourceSans.variable} h-full antialiased`}
      style={tokenCssVariables() as CSSProperties}
    >
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="sr-only z-50 rounded bg-surface px-4 py-2 text-ink focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
        >
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
