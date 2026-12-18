"use client";

import { useSyncExternalStore, useEffect, useState } from "react";
import Link from "next/link";
import { useTheme } from "next-themes";
import { Check, ChevronDown } from "lucide-react";

export function LogoMark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M4 7.5L12 3.5L20 7.5V16.5L12 20.5L4 16.5V7.5Z" fill="var(--primary)" />
      <path d="M12 3.5L20 7.5L12 11.5L4 7.5L12 3.5Z" fill="var(--selected-foreground)" />
      <path d="M12 11.5L20 7.5V16.5L12 20.5V11.5Z" fill="var(--primary-hover)" />
    </svg>
  );
}

const themes = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "System" },
] as const;

const subscribeNoop = () => () => {};
const getClientSnapshot = () => true;
const getServerSnapshot = () => false;

export function SiteHeader() {
  const { theme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(subscribeNoop, getClientSnapshot, getServerSnapshot);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-background px-6">
      <Link
        href="/"
        className="inline-flex items-center gap-2 rounded-sm text-foreground"
        aria-label="Site Studio home"
      >
        <LogoMark />
        <span className="text-base font-semibold leading-6 tracking-[-0.1px]">Site Studio</span>
      </Link>

      <nav aria-label="Primary" className="flex items-center gap-6">
        <Link
          href="/projects"
          className="text-sm font-medium leading-5 text-secondary transition-colors hover:text-foreground"
        >
          My projects
        </Link>

        <div className="relative">
          <button
            type="button"
            aria-label="Account and appearance menu"
            aria-expanded={open}
            onClick={() => setOpen((value) => !value)}
            className="flex items-center gap-1 rounded-full p-1 transition-colors hover:bg-surface-secondary"
          >
            <span className="flex size-7 items-center justify-center rounded-full border border-border bg-surface-secondary text-xs font-medium text-secondary">
              Y
            </span>
            <ChevronDown size={16} className="text-secondary" aria-hidden="true" />
          </button>

          {open ? (
            <div className="absolute right-0 top-10 z-20 w-56 rounded-xl border border-border bg-surface-elevated p-2 shadow-lg">
              <p className="px-2 py-2 text-xs font-medium leading-4 text-muted">
                Appearance
              </p>
              {themes.map((item) => (
                <button
                  key={item.value}
                  type="button"
                  onClick={() => setTheme(item.value)}
                  className="flex w-full items-center justify-between rounded-lg px-2 py-2 text-left text-sm leading-5 text-foreground transition-colors hover:bg-surface-secondary"
                >
                  {item.label}
                  {mounted && theme === item.value ? (
                    <Check size={16} aria-hidden="true" />
                  ) : null}
                </button>
              ))}
              <p className="mt-2 border-t border-border px-2 pt-2 text-xs leading-4 text-muted">
                Account service is not connected
              </p>
            </div>
          ) : null}
        </div>
      </nav>
    </header>
  );
}
