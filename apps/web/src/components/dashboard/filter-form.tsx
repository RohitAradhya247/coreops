"use client";

import Form from "next/form";
import { useRef, type ReactNode } from "react";

/**
 * A GET form that also submits when a select changes. Without JavaScript it is a plain form
 * with an Apply button; with it, next/form navigates client-side and keeps the scroll position.
 */
export function FilterForm({ action, children }: { action: string; children: ReactNode }) {
  const ref = useRef<HTMLFormElement>(null);
  return (
    <Form
      ref={ref}
      action={action}
      scroll={false}
      onChange={(event) => {
        if (event.target instanceof HTMLSelectElement) ref.current?.requestSubmit();
      }}
      className="flex flex-col gap-4"
    >
      {children}
    </Form>
  );
}
