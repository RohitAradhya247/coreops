import type { Metadata } from "next";
import Link from "next/link";
import { forbidden, notFound } from "next/navigation";

import { ChartError } from "@/components/dashboard/states";
import { documentBlocks } from "@/lib/chat/format";
import { getSession, hasPermission } from "@/server/auth";
import { getDocument } from "@/server/chat";

export const metadata: Metadata = { title: "Company document" };

/**
 * One synthetic company document, section by section: where the chatbot's citations link to.
 * The text is rendered as plain paragraphs and lists, never as HTML.
 */
export default async function DocumentPage({ params }: { params: Promise<{ slug: string }> }) {
  const session = await getSession();
  if (!hasPermission(session, "chat:use")) forbidden();
  const { slug } = await params;
  if (!/^[a-z0-9-]{1,64}$/.test(slug)) notFound();
  const doc = await getDocument(slug);
  if (!doc.ok) {
    if (doc.failure.kind === "not_found") notFound();
    return <ChartError failure={doc.failure} resetHref="/ask" retryHref={`/docs/${slug}`} />;
  }
  const seen = new Set<string>();
  return (
    <article className="flex max-w-[72ch] flex-col gap-6">
      <header className="flex flex-col gap-3">
        <p className="text-sm">
          <Link href="/ask" className="text-brand-strong underline">
            Ask CoreOps
          </Link>
        </p>
        <h1 className="text-4xl font-semibold text-ink sm:text-5xl">{doc.data.title}</h1>
        <p
          role="note"
          className="rounded-control border-l-2 border-caution bg-caution-wash px-3 py-2 text-sm text-caution-text"
        >
          Synthetic document, written for the CoreOps portfolio project. The Marketplace is
          fictional and the rules in it are invented. Version {doc.data.version}.
        </p>
      </header>
      {doc.data.sections.map((section, i) => {
        const first = !seen.has(section.anchor);
        seen.add(section.anchor);
        const heading = section.section.split(" › ").slice(1).join(" › ");
        return (
          <section key={i} id={first ? section.anchor : undefined} className="flex flex-col gap-2">
            {first && heading && <h2 className="text-lg font-semibold text-ink">{heading}</h2>}
            {documentBlocks(section.text).map((block, j) =>
              block.kind === "paragraph" ? (
                <p key={j} className="leading-relaxed text-ink-secondary">
                  {block.text}
                </p>
              ) : block.ordered ? (
                <ol key={j} className="list-decimal pl-6 text-ink-secondary">
                  {block.items.map((item, k) => (
                    <li key={k}>{item}</li>
                  ))}
                </ol>
              ) : (
                <ul key={j} className="list-disc pl-6 text-ink-secondary">
                  {block.items.map((item, k) => (
                    <li key={k}>{item}</li>
                  ))}
                </ul>
              ),
            )}
          </section>
        );
      })}
    </article>
  );
}
