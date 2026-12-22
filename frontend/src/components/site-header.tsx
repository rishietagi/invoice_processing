"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Check an invoice" },
  { href: "/history", label: "History" },
];

function activeHref(pathname: string | null): string | null {
  if (!pathname) return null;
  if (pathname.startsWith("/history")) return "/history";
  return "/";
}

/** The header itself; `active` is null while the URL is not known yet (prerendered shell). */
export function HeaderShell({ active }: { active: string | null }) {
  return (
    <header className="sticky top-0 z-20 border-b border-rule bg-paper/90 backdrop-blur-sm">
      <div className="mx-auto flex h-16 w-full max-w-[1280px] items-center gap-6 px-4 sm:gap-10 sm:px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5 text-ink">
          <span className="font-display text-[1.35rem] font-semibold leading-none tracking-tight">Countersign</span>
          <span className="hidden border-l border-rule-strong pl-2.5 text-sm text-ink-2 md:inline">Invoice checks</span>
        </Link>
        <nav aria-label="Main" className="ml-auto flex h-full items-stretch gap-5 whitespace-nowrap sm:gap-7">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active === item.href ? "page" : undefined}
              className={cn(
                "flex items-center border-b-2 text-sm font-medium transition-colors",
                active === item.href ? "border-ink text-ink" : "border-transparent text-ink-2 hover:text-ink",
              )}
            >
              {item.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}

export function SiteHeader() {
  return <HeaderShell active={activeHref(usePathname())} />;
}
