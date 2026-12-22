"use client";

import { Fragment, useEffect, useState } from "react";
import Link from "next/link";
import { ChevronDown, Search } from "lucide-react";
import { api, formatDate, rupees, type PoLineView, type PurchaseOrderView } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

const qty = (v: string | number) => Number(v).toLocaleString("en-IN", { maximumFractionDigits: 3 });

/** Billed vs ordered, as a bar. Over 100% never happens here: the ledger refuses to overrun a PO. */
function UsageBar({ used, total, className }: { used: number; total: number; className?: string }) {
  const pct = total > 0 ? Math.min(used / total, 1) * 100 : 0;
  return (
    <div className={cn("h-1.5 overflow-hidden rounded-full bg-rule", className)} role="img" aria-label={`${Math.round(pct)}% billed`}>
      <div className="h-full rounded-full bg-bar" style={{ width: `${pct}%` }} />
    </div>
  );
}

function LineRow({ line }: { line: PoLineView }) {
  const byValue = line.billing_basis === "value";
  const ordered = Number(byValue ? line.ordered_value : line.ordered_qty);
  const billed = Number(byValue ? line.billed_value : line.billed_qty);
  const open = Number(byValue ? line.open_value : line.open_qty);
  const fmt = (v: number) => (byValue ? rupees(v) : `${qty(v)} ${line.uom}`);
  return (
    <tr className="border-t border-rule align-top">
      <td className="py-2.5 pr-4">
        <span className="text-ink">{line.description}</span>
        <span className="block text-xs text-ink-2">
          Line {line.line_no}
          {line.item_code ? `, ${line.item_code}` : ""}, {rupees(line.unit_price)} each, GST {Number(line.gst_rate)}%
        </span>
      </td>
      <td className="figures py-2.5 pr-4 text-right text-ink">{fmt(ordered)}</td>
      <td className="figures py-2.5 pr-4 text-right text-ink">{fmt(billed)}</td>
      <td className={cn("figures py-2.5 pr-4 text-right font-semibold", open === 0 ? "text-ink-3" : "text-ink")}>{fmt(open)}</td>
      <td className="w-40 py-3.5 pr-4">
        <UsageBar used={billed} total={ordered} />
      </td>
      <td className="py-2.5 text-xs text-ink-2">
        {line.drawdowns.length === 0
          ? "Not billed yet"
          : line.drawdowns.map((d, i) => (
              <span key={i} className="block">
                <Link href={`/runs/${d.run_id}`} className="font-medium text-ink underline decoration-rule-strong underline-offset-2 hover:decoration-ink">
                  {d.display_id}
                </Link>{" "}
                {byValue ? rupees(d.value) : `${qty(d.quantity)} ${line.uom}`}
                {d.posted_by !== "system" && <span className="text-ink-3">, approved by {d.posted_by}</span>}
              </span>
            ))}
      </td>
    </tr>
  );
}

export function PurchaseOrders() {
  const [pos, setPos] = useState<PurchaseOrderView[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Record<string, boolean>>({});

  useEffect(() => {
    api.pos().then((r) => setPos(r.items)).catch((e) => setError(e.message));
  }, []);

  const q = query.trim().toLowerCase();
  const visible = (pos ?? []).filter(
    (p) => !q || p.po_number.toLowerCase().includes(q) || (p.vendor?.name ?? "").toLowerCase().includes(q),
  );

  return (
    <section aria-label="Purchase orders">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-3">
        <p className="max-w-[60ch] text-sm text-ink-2">
          Every purchase order and how much of it has been billed. Balances come from the PO ledger: only approved
          invoices draw a PO down, and each draw-down links to the invoice that made it.
        </p>
        <label className="relative block w-full sm:w-72">
          <span className="sr-only">Search purchase orders</span>
          <Search aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-ink-3" />
          <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="PO number or vendor" className="bg-sheet pl-8" />
        </label>
      </div>

      {error && <p role="alert" className="mt-4 text-sm text-reject">{error}</p>}
      {pos === null && !error && <p className="py-6 text-sm text-ink-2">Loading purchase orders…</p>}

      {pos && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-sm">
            <thead>
              <tr className="border-b border-rule text-left text-ink-2">
                <th className="py-2.5 pr-4 font-medium">Purchase order</th>
                <th className="py-2.5 pr-4 font-medium">Vendor</th>
                <th className="py-2.5 pr-4 font-medium">Status</th>
                <th className="py-2.5 pr-4 text-right font-medium">Ordered</th>
                <th className="py-2.5 pr-4 text-right font-medium">Billed</th>
                <th className="py-2.5 pr-4 text-right font-medium">Still open</th>
                <th className="w-40 py-2.5 font-medium">Used</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((po) => {
                const ordered = Number(po.ordered_value);
                const billed = Number(po.billed_value);
                const expanded = !!open[po.po_number];
                return (
                  <Fragment key={po.po_number}>
                    <tr
                      onClick={() => setOpen((o) => ({ ...o, [po.po_number]: !expanded }))}
                      className="cursor-pointer border-b border-rule hover:bg-sheet"
                    >
                      <td className="py-3 pr-4">
                        <button
                          type="button"
                          aria-expanded={expanded}
                          onClick={(e) => {
                            e.stopPropagation();
                            setOpen((o) => ({ ...o, [po.po_number]: !expanded }));
                          }}
                          className="inline-flex items-center gap-1.5 font-semibold text-ink"
                        >
                          <ChevronDown aria-hidden className={cn("size-4 text-ink-3 transition-transform", expanded && "rotate-180")} />
                          {po.po_number}
                        </button>
                        <span className="block pl-[1.375rem] text-xs text-ink-2">
                          {formatDate(po.po_date)}{po.buyer ? `, buyer ${po.buyer}` : ""}
                        </span>
                      </td>
                      <td className="py-3 pr-4 text-ink">
                        {po.vendor?.name ?? "–"}
                        {po.vendor && po.vendor.status !== "active" && (
                          <span className="block text-xs font-semibold text-reject">Vendor {po.vendor.status}</span>
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-0.5 text-xs font-semibold",
                            po.status === "open" ? "bg-approve-tint text-approve" : "bg-rule text-ink-2",
                          )}
                        >
                          {po.status === "open" ? "Open" : po.status === "closed" ? "Closed" : "Cancelled"}
                        </span>
                        {po.is_recurring && <span className="mt-1 block text-xs text-ink-2">Recurring, monthly</span>}
                      </td>
                      <td className="figures py-3 pr-4 text-right text-ink">{rupees(ordered)}</td>
                      <td className="figures py-3 pr-4 text-right text-ink">{rupees(billed)}</td>
                      <td className="figures py-3 pr-4 text-right font-semibold text-ink">
                        {po.status === "open" ? rupees(ordered - billed) : <span className="font-normal text-ink-3" title="A closed PO cannot be billed">–</span>}
                      </td>
                      <td className="py-4">
                        <UsageBar used={billed} total={ordered} />
                        <span className="figures mt-1 block text-xs text-ink-2">{ordered ? Math.round((billed / ordered) * 100) : 0}% billed</span>
                      </td>
                    </tr>
                    {expanded && (
                      <tr className="border-b border-rule bg-sheet/60">
                        <td colSpan={7} className="px-4 pb-4 pt-1">
                          <table className="w-full text-sm">
                            <thead>
                              <tr className="text-left text-xs text-ink-2">
                                <th className="py-2 pr-4 font-medium">Line</th>
                                <th className="py-2 pr-4 text-right font-medium">Ordered</th>
                                <th className="py-2 pr-4 text-right font-medium">Billed</th>
                                <th className="py-2 pr-4 text-right font-medium">Still open</th>
                                <th className="py-2 pr-4 font-medium">Used</th>
                                <th className="py-2 font-medium">Billed by</th>
                              </tr>
                            </thead>
                            <tbody>
                              {po.lines.map((line) => <LineRow key={line.line_no} line={line} />)}
                            </tbody>
                          </table>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
          {visible.length === 0 && <p className="py-6 text-sm text-ink-2">No purchase order matches “{query}”.</p>}
        </div>
      )}
    </section>
  );
}
