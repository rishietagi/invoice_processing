"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Check, Clock, Search, X } from "lucide-react";
import {
  api, formatDate, ruleLabel, rupees, rupeesCompact,
  type FinalOutcome, type RunListItem, type Stats,
} from "@/lib/api";
import { OutcomeTag } from "@/components/outcome-tag";
import { PurchaseOrders } from "@/components/purchase-orders";
import { Input } from "@/components/ui/input";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

type View = "pending_review" | "approved" | "rejected" | "all";

const VIEWS: { key: View; label: string }[] = [
  { key: "pending_review", label: "Waiting for review" },
  { key: "approved", label: "Approved" },
  { key: "rejected", label: "Rejected" },
  { key: "all", label: "All invoices" },
];

const TILES: { key: FinalOutcome; label: string; icon: typeof Check; tone: string; note: string }[] = [
  { key: "pending_review", label: "Waiting for review", icon: Clock, tone: "text-hold", note: "held until a person decides" },
  { key: "approved", label: "Approved", icon: Check, tone: "text-approve", note: "cleared for payment" },
  { key: "rejected", label: "Rejected", icon: X, tone: "text-reject", note: "stopped, not payable" },
];

export default function HistoryPage() {
  const router = useRouter();
  const [stats, setStats] = useState<Stats | null>(null);
  const [runs, setRuns] = useState<RunListItem[] | null>(null);
  const [view, setView] = useState<View>("pending_review");
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<"invoices" | "pos">("invoices");

  // Refresh when the page is shown and whenever the window regains focus, so the list is never stale
  // (e.g. after the history was cleared in another tab).
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const onFocus = () => setRefresh((n) => n + 1);
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, []);

  useEffect(() => {
    api.stats().then(setStats).catch((e) => setError(e.message));
  }, [refresh]);

  // Search runs on the server; the view tabs filter the same list locally so counts stay consistent.
  useEffect(() => {
    const t = setTimeout(() => {
      api.runs({ q: query.trim() || undefined }).then((r) => setRuns(r.items)).catch((e) => setError(e.message));
    }, 200);
    return () => clearTimeout(t);
  }, [query, refresh]);

  const counts = useMemo(() => {
    const c: Record<View, number> = { pending_review: 0, approved: 0, rejected: 0, all: 0 };
    for (const r of runs ?? []) {
      c.all += 1;
      if (r.final_outcome) c[r.final_outcome] += 1;
    }
    return c;
  }, [runs]);

  const visible = (runs ?? []).filter((r) => r.status === "completed" && (view === "all" || r.final_outcome === view));
  const maxReason = Math.max(1, ...(stats?.top_reasons.map((r) => r.runs) ?? [1]));

  return (
    <main className="mx-auto w-full max-w-[1280px] px-4 py-10 sm:px-6">
      <h1 className="font-display text-[2.6rem] font-medium leading-tight text-ink">History</h1>
      <p className="mt-2 text-ink-2">
        {mode === "invoices"
          ? "Every invoice that has been checked, and what happened to it."
          : "The purchase orders invoices are checked against, with what is still open on each."}
      </p>

      <div role="tablist" aria-label="What to show" className="mt-6 inline-flex rounded-lg border border-rule bg-sheet p-1">
        {([["invoices", "Invoices"], ["pos", "Purchase orders"]] as const).map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={mode === key}
            onClick={() => setMode(key)}
            className={cn(
              "rounded-md px-4 py-1.5 text-sm font-semibold transition-colors",
              mode === key ? "bg-ink text-sheet" : "text-ink-2 hover:text-ink",
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {mode === "pos" ? (
        <div className="mt-8">
          <PurchaseOrders />
        </div>
      ) : (
      <>

      {error && <p role="alert" className="mt-4 border-l-2 border-reject pl-3 text-sm text-reject">{error}</p>}

      {/* ---- totals and reasons ------------------------------------------------------ */}
      <div className="mt-8 grid gap-10 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <section aria-label="Totals by outcome" className="grid grid-cols-3 border-y border-rule">
          {TILES.map((tile, i) => {
            const data = stats?.by_outcome[tile.key];
            const Icon = tile.icon;
            return (
              <div key={tile.key} className={cn("px-3 py-5 sm:px-6", i > 0 && "border-l border-rule", i === 0 && "pl-0")}>
                <p className={cn("flex items-center gap-1.5 text-sm font-medium", tile.tone)}>
                  <Icon aria-hidden className="size-4" strokeWidth={2.5} /> {tile.label}
                </p>
                <p className="figures mt-2 font-display text-[2rem] font-medium leading-none text-ink sm:text-[2.6rem]">{data?.count ?? 0}</p>
                <p className="figures mt-2 text-sm text-ink">{rupeesCompact(data?.value ?? 0)}</p>
                <p className="hidden text-xs text-ink-2 sm:block">{tile.note}</p>
              </div>
            );
          })}
          {stats && stats.holds_released_by_reviewers > 0 && (
            <p className="col-span-3 border-t border-rule py-3 text-sm text-ink-2">
              Reviewers approved {stats.holds_released_by_reviewers} held invoice
              {stats.holds_released_by_reviewers === 1 ? "" : "s"} after checking them. The system&apos;s original
              decision is kept on each one.
            </p>
          )}
        </section>

        <section aria-labelledby="reasons-heading">
          <h2 id="reasons-heading" className="font-display text-xl font-medium text-ink">Why invoices stopped</h2>
          <p className="text-sm text-ink-2">Number of invoices each check held or rejected.</p>
          {stats && stats.top_reasons.length === 0 ? (
            <p className="mt-4 text-sm text-ink-2">No invoice has been stopped yet.</p>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {stats?.top_reasons.map((reason) => (
                <li key={reason.code}>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <div className="grid grid-cols-[minmax(0,15rem)_minmax(0,1fr)_2rem] items-center gap-3 rounded-sm py-0.5 text-sm outline-none focus-visible:outline-2" tabIndex={0}>
                        <span className="truncate text-ink">{ruleLabel(reason.code)}</span>
                        <span className="h-2 rounded-r-[4px] bg-bar" style={{ width: `${(reason.runs / maxReason) * 100}%` }} />
                        <span className="figures text-right text-ink">{reason.runs}</span>
                      </div>
                    </TooltipTrigger>
                    <TooltipContent side="top">
                      {ruleLabel(reason.code)} ({reason.code}): {reason.runs} invoice{reason.runs === 1 ? "" : "s"}
                    </TooltipContent>
                  </Tooltip>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* ---- the list ---------------------------------------------------------------------- */}
      <section aria-label="Invoices" className="mt-12">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule">
          <div role="tablist" aria-label="Filter by outcome" className="flex flex-wrap gap-x-6">
            {VIEWS.map((v) => (
              <button
                key={v.key}
                role="tab"
                aria-selected={view === v.key}
                onClick={() => setView(v.key)}
                className={cn(
                  "-mb-px border-b-2 pb-2.5 text-sm transition-colors",
                  view === v.key ? "border-ink font-medium text-ink" : "border-transparent text-ink-2 hover:text-ink",
                )}
              >
                {v.label} <span className="figures text-ink-2">{counts[v.key]}</span>
              </button>
            ))}
          </div>
          <label className="relative mb-2 block w-full sm:w-72">
            <span className="sr-only">Search invoices</span>
            <Search aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-ink-3" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Vendor, invoice number or RUN id"
              className="bg-sheet pl-8"
            />
          </label>
        </div>

        {runs === null ? (
          <p className="py-6 text-sm text-ink-2">Loading invoices…</p>
        ) : visible.length === 0 ? (
          <div className="py-10">
            <p className="text-ink">
              {view === "pending_review" ? "Nothing is waiting for review." : "No invoices here yet."}
            </p>
            <Link href="/" className="mt-2 inline-block text-sm text-ink underline underline-offset-2">Check an invoice</Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead>
                <tr className="border-b border-rule text-left text-ink-2">
                  <th className="py-2.5 pr-4 font-medium">Run</th>
                  <th className="py-2.5 pr-4 font-medium">Vendor and invoice</th>
                  <th className="py-2.5 pr-4 text-right font-medium">Amount</th>
                  <th className="py-2.5 pr-4 font-medium">Outcome</th>
                  <th className="py-2.5 font-medium">Why</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((run) => (
                  <tr
                    key={run.id}
                    onClick={() => router.push(`/runs/${run.id}`)}
                    className="cursor-pointer border-b border-rule align-top hover:bg-sheet"
                  >
                    <td className="py-3 pr-4">
                      <Link href={`/runs/${run.id}`} className="font-medium text-ink underline-offset-2 hover:underline" onClick={(e) => e.stopPropagation()}>
                        {run.display_id}
                      </Link>
                      <span className="block text-xs text-ink-2">{formatDate(run.created_at, true)}</span>
                    </td>
                    <td className="py-3 pr-4">
                      <span className="text-ink">{run.vendor_name ?? run.file_name}</span>
                      <span className="block text-xs text-ink-2">
                        {run.invoice_number ? `Invoice ${run.invoice_number}` : "No invoice number"}
                        {run.po_number ? `, ${run.po_number}` : ""}
                      </span>
                    </td>
                    <td className="figures py-3 pr-4 text-right text-ink">{rupees(run.total)}</td>
                    <td className="py-3 pr-4">
                      {run.final_outcome && <OutcomeTag outcome={run.final_outcome} />}
                      {run.system_verdict === "hold" && run.final_outcome !== "pending_review" && (
                        <span className="block text-xs text-ink-2">after review; system held it</span>
                      )}
                    </td>
                    <td className="py-3 text-ink-2">
                      {run.reasons.length === 0 ? "All checks passed" : run.reasons.map(ruleLabel).join(", ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      </>
      )}
    </main>
  );
}
