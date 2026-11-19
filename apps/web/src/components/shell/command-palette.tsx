"use client";

import { CSPProvider } from "@base-ui/react/csp-provider";
import { Dialog } from "@base-ui/react/dialog";
import { FileText, MessagesSquare, Search } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useState,
  useSyncExternalStore,
  type KeyboardEvent,
} from "react";

import { hrefWithFilters, type AppPage } from "@/lib/pages";
import { ASK_PREFILL_EVENT, ASK_PREFILL_KEY, paletteItems, type PaletteItem } from "@/lib/palette";

interface CommandPaletteProps {
  /** The pages this role can open (the server passes them in). */
  pages: AppPage[];
  /** CSP nonce for any style element Base UI adds. */
  nonce?: string;
}

const noSubscription = () => () => {};

function isMac(): boolean {
  return typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
}

/**
 * The Cmd+K (Ctrl+K) palette: jump to a page or start a question for Ask CoreOps. A modal dialog
 * (Base UI: focus trap, Esc, focus returns to the trigger) holding a combobox and a listbox in
 * the WAI-ARIA combobox pattern: arrow keys, Home/End and Enter, with aria-activedescendant.
 */
export function CommandPalette({ pages, nonce }: CommandPaletteProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  // Read in the browser only: the server can't know the reader's platform.
  const shortcut = useSyncExternalStore(
    noSubscription,
    () => (isMac() ? "⌘K" : "Ctrl K"),
    () => "Ctrl K",
  );
  const listId = useId();
  const items = useMemo(() => paletteItems(pages, query), [pages, query]);

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        setOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const changeOpen = (next: boolean) => {
    setOpen(next);
    if (!next) {
      setQuery("");
      setActive(0);
    }
  };

  const choose = useCallback(
    (item: PaletteItem | undefined) => {
      if (!item) return;
      changeOpen(false);
      if (item.kind === "page") {
        router.push(hrefWithFilters(item.page, searchParams));
        return;
      }
      try {
        sessionStorage.setItem(ASK_PREFILL_KEY, item.question);
      } catch {
        // No storage: the event still reaches the Ask page if it's open.
      }
      if (pathname === "/ask") {
        window.dispatchEvent(new CustomEvent(ASK_PREFILL_EVENT, { detail: item.question }));
      } else {
        router.push("/ask");
      }
    },
    [pathname, router, searchParams],
  );

  const onInputKey = (event: KeyboardEvent<HTMLInputElement>) => {
    const last = items.length - 1;
    const moves: Record<string, number> = {
      ArrowDown: Math.min(active + 1, last),
      ArrowUp: Math.max(active - 1, 0),
      Home: 0,
      End: last,
    };
    if (event.key in moves) {
      event.preventDefault();
      setActive(Math.max(0, moves[event.key]));
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(items[active]);
    }
  };

  const optionId = (item: PaletteItem) => `${listId}-${item.id}`;
  const current = items[Math.min(active, items.length - 1)];

  return (
    <CSPProvider nonce={nonce}>
      <Dialog.Root open={open} onOpenChange={changeOpen}>
        {/* One trigger: an icon button on phones, a search box from lg up. */}
        <Dialog.Trigger
          aria-label="Search pages or ask CoreOps"
          className="inline-flex size-10 items-center justify-center gap-2 rounded-control border border-control bg-surface text-sm text-ink-muted hover:text-ink lg:h-9 lg:w-full lg:max-w-sm lg:justify-start lg:px-3"
        >
          <Search aria-hidden className="size-4 shrink-0" />
          <span aria-hidden className="hidden truncate lg:inline">
            Search pages or ask CoreOps
          </span>
          <kbd
            aria-hidden
            className="ml-auto hidden rounded-control border border-rule px-1.5 text-xs text-ink-muted lg:inline"
          >
            {shortcut}
          </kbd>
        </Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Backdrop className="fixed inset-0 z-40 bg-scrim" />
          <Dialog.Popup className="fixed top-[12vh] left-1/2 z-50 flex max-h-[70vh] w-[min(36rem,calc(100vw-2rem))] -translate-x-1/2 flex-col overflow-hidden rounded-dialog border border-rule bg-surface shadow-popover">
            <Dialog.Title className="sr-only">Search pages or ask CoreOps</Dialog.Title>
            <div className="flex items-center gap-3 border-b border-rule px-4">
              <Search aria-hidden className="size-4 shrink-0 text-ink-muted" />
              <input
                autoFocus
                role="combobox"
                aria-expanded="true"
                aria-controls={listId}
                aria-autocomplete="list"
                aria-activedescendant={current ? optionId(current) : undefined}
                aria-label="Search pages or ask CoreOps"
                placeholder="Search pages or type a question"
                value={query}
                maxLength={500}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActive(0);
                }}
                onKeyDown={onInputKey}
                className="h-12 w-full bg-transparent text-md text-ink outline-none placeholder:text-ink-muted"
              />
            </div>
            <ul id={listId} role="listbox" aria-label="Results" className="overflow-y-auto p-2">
              {items.length === 0 && (
                <li role="presentation" className="px-3 py-6 text-center text-sm text-ink-muted">
                  No page matches. Pages your role can open are listed when the box is empty.
                </li>
              )}
              {items.map((item, i) => {
                const Icon = item.kind === "ask" ? MessagesSquare : FileText;
                const selected = current?.id === item.id;
                return (
                  <li
                    key={item.id}
                    id={optionId(item)}
                    role="option"
                    aria-selected={selected}
                    onMouseMove={() => setActive(i)}
                    onClick={() => choose(item)}
                    className={`flex cursor-pointer items-start gap-3 rounded-control px-3 py-2.5 ${
                      selected ? "bg-brand-wash" : ""
                    }`}
                  >
                    <Icon aria-hidden className="mt-0.5 size-4 shrink-0 text-ink-muted" />
                    <span className="flex min-w-0 flex-col">
                      <span
                        className={`break-words text-base ${selected ? "font-semibold text-brand-strong" : "text-ink"}`}
                      >
                        {item.label}
                      </span>
                      <span className="text-sm text-ink-muted">{item.hint}</span>
                    </span>
                  </li>
                );
              })}
            </ul>
            <p className="border-t border-rule px-4 py-2 text-xs text-ink-muted">
              Up and down arrows to choose, Enter to open, Esc to close.
            </p>
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root>
    </CSPProvider>
  );
}
