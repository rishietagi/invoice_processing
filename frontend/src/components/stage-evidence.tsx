import { Linkified } from "@/components/linkified";
import { formatDate, rupees, type Rule } from "@/lib/api";
import { cn } from "@/lib/utils";

/* Visual evidence for the rules that carry numbers. Every visual is drawn from the rule's own recorded
   evidence (the same values the decision used), and always comes with words, never colour alone. */

type Ev = Record<string, unknown>;
const num = (v: unknown) => Number(v ?? 0);
const qty = (v: unknown) => num(v).toLocaleString("en-IN", { maximumFractionDigits: 3 });

export function RuleEvidence({ rule }: { rule: Rule }) {
  const ev = rule.evidence as Ev;
  if ((rule.code === "TOL-PRICE" || rule.code === "TOL-UNDER") && num(ev.impact) !== 0) return <PriceMeter ev={ev} />;
  if ((rule.code === "LEDGER-BALANCE" || rule.code === "LEDGER-OVERRUN") && ev.basis) return <PoBalance ev={ev} />;
  if (rule.code === "BANK-MISMATCH" || rule.code === "BANK-MATCH") return <BankCompare ev={ev} mismatch={rule.code === "BANK-MISMATCH"} />;
  if (["DUP-EXACT", "DUP-SUSPECT", "DUP-IN-QUEUE", "DUP-NUMBER-CONFLICT"].includes(rule.code)) return <DuplicateCompare ev={ev} />;
  if (rule.code === "PO-MISSING" && Array.isArray(ev.suggestions) && ev.suggestions.length) return <PoSuggestions ev={ev} />;
  return null;
}

/** "Overcharge ₹60 of ₹120 allowed" as a meter. The track is a lighter step of the fill's own colour. */
function PriceMeter({ ev }: { ev: Ev }) {
  const impact = num(ev.impact);
  const limit = num(ev.limit);
  if (impact < 0) {
    return (
      <p className="mt-2 text-xs text-ink-2">
        Billed {rupees(-impact)} below the PO price ({String(ev.variance_pct)}%).
      </p>
    );
  }
  const over = impact > limit;
  const used = limit > 0 ? Math.min(impact / limit, 1) : 1;
  return (
    <div className="mt-2.5 max-w-md">
      <div className={cn("relative h-2 overflow-hidden rounded-full", over ? "bg-reject-tint" : "bg-approve-tint")}>
        <div className={cn("h-full rounded-full", over ? "bg-reject" : "bg-approve")} style={{ width: `${used * 100}%` }} />
      </div>
      <p className="figures mt-1.5 text-xs text-ink-2">
        {over ? (
          <span className="text-reject">Overcharge {rupees(impact)}, more than the {rupees(limit)} allowed</span>
        ) : (
          <>Overcharge {rupees(impact)} of {rupees(limit)} allowed ({Math.round(used * 100)}% of tolerance used)</>
        )}
        <span className="block text-ink-3">Limit = {String(ev.limit_rule)}</span>
      </p>
    </div>
  );
}

/** A PO line's draw-down: billed before, this invoice, what is left (or the overrun). */
function PoBalance({ ev }: { ev: Ev }) {
  const byValue = ev.basis === "value";
  const ordered = num(byValue ? ev.ordered_value : ev.ordered_qty);
  const open = num(byValue ? ev.open_value : ev.open_qty);
  const before = ordered - open;
  const now = num(ev.this_invoice);
  const fits = Math.min(now, open);
  const over = Math.max(now - open, 0);
  const left = Math.max(open - now, 0);
  const scale = Math.max(ordered, before + now) || 1;
  const fmt = (v: number) => (byValue ? rupees(v) : qty(v));
  const pct = (v: number) => `${(v / scale) * 100}%`;
  const segments = [
    { key: "before", w: before, className: "bg-ink-3/45", label: `Billed before ${fmt(before)}` },
    { key: "now", w: fits, className: "bg-bar", label: `This invoice ${fmt(now)}` },
    { key: "over", w: over, className: "bg-reject", label: `Over the PO by ${fmt(over)}` },
    { key: "left", w: left, className: "bg-rule", label: `Left after this ${fmt(left)}` },
  ].filter((s) => s.w > 0);

  return (
    <div className="mt-2.5 max-w-md">
      <div className="flex h-2.5 gap-[2px] overflow-hidden rounded-full" role="img" aria-label={segments.map((s) => s.label).join(", ")}>
        {segments.map((s) => (
          <span key={s.key} className={cn("h-full first:rounded-l-full last:rounded-r-full", s.className)} style={{ width: pct(s.w) }} />
        ))}
      </div>
      <ul className="figures mt-1.5 flex flex-wrap gap-x-4 gap-y-0.5 text-xs text-ink-2">
        <li className="text-ink-3">PO line {String(ev.po_line)}: {fmt(ordered)} ordered</li>
        {segments.map((s) => (
          <li key={s.key} className={cn("flex items-center gap-1.5", s.key === "over" && "text-reject")}>
            <span aria-hidden className={cn("size-2 rounded-full", s.className)} />
            {s.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Compare({ head, rows }: { head: [React.ReactNode, React.ReactNode]; rows: { label: string; a: string; b: string; flag?: "same" | "differs" }[] }) {
  return (
    <table className="figures mt-2.5 w-full max-w-lg text-xs">
      <thead>
        <tr className="text-left text-ink-3">
          <th className="w-20 py-1 font-medium" />
          <th className="py-1 font-medium">{head[0]}</th>
          <th className="py-1 font-medium">{head[1]}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} className="border-t border-rule">
            <td className="py-1.5 text-ink-3">{r.label}</td>
            <td className={cn("py-1.5", r.flag === "differs" && "font-semibold text-reject", r.flag === "same" && "font-semibold text-hold")}>{r.a}</td>
            <td className={cn("py-1.5", r.flag === "same" && "font-semibold text-hold", r.flag === "differs" ? "text-ink" : "text-ink-2")}>{r.b}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function BankCompare({ ev, mismatch }: { ev: Ev; mismatch: boolean }) {
  if (!mismatch) return null; // a match needs no picture
  const rows = [
    { label: "Account", a: String(ev.invoice_account ?? "–"), b: String(ev.master_account ?? "–") },
    { label: "IFSC", a: String(ev.invoice_ifsc ?? "–"), b: String(ev.master_ifsc ?? "–") },
  ].map((r) => ({ ...r, flag: r.a !== r.b ? ("differs" as const) : undefined }));
  return <Compare head={["On this invoice", "In the vendor master"]} rows={rows} />;
}

function DuplicateCompare({ ev }: { ev: Ev }) {
  const thisNumber = String(ev.this_number ?? ev.invoice_number ?? "–");
  const earlierNumber = String(ev.earlier_number ?? "–");
  const rows: { label: string; a: string; b: string; flag?: "same" | "differs" }[] = [
    { label: "Number", a: thisNumber, b: earlierNumber, flag: ev.normalised ? "same" : undefined },
  ];
  if (ev.this_date || ev.earlier_date) {
    rows.push({ label: "Date", a: formatDate(String(ev.this_date ?? "")), b: formatDate(String(ev.earlier_date ?? "")) });
  }
  const sameTotal = ev.this_total != null && ev.earlier_total != null && num(ev.this_total) === num(ev.earlier_total);
  rows.push({ label: "Total", a: rupees(String(ev.this_total ?? "")), b: rupees(String(ev.earlier_total ?? "")), flag: sameTotal ? "same" : "differs" });
  return (
    <>
      <Compare head={["This invoice", <Linkified key="e" text={String(ev.earlier_run ?? "Earlier")} />]} rows={rows} />
      {ev.normalised ? (
        <p className="mt-1 text-xs text-ink-2">Both numbers read as “{String(ev.normalised)}” once separators and leading zeros are removed.</p>
      ) : null}
      {ev.days_apart != null && <p className="mt-1 text-xs text-ink-2">{String(ev.days_apart)} day(s) apart, within the {String(ev.window_days)}-day window.</p>}
    </>
  );
}

function PoSuggestions({ ev }: { ev: Ev }) {
  const list = ev.suggestions as { po_number: string; strong: boolean; score: number; lines_matched: string; rates_within_tolerance: string; quantities_within_open_balance: string }[];
  return (
    <ul className="mt-2.5 max-w-lg space-y-2">
      {list.map((s, i) => (
        <li key={s.po_number} className="rounded-md border border-rule bg-paper px-3 py-2 text-xs">
          <div className="flex items-baseline justify-between gap-3">
            <span className="font-semibold text-ink">
              {i === 0 && "Suggested: "}{s.po_number}
              <span className={cn("ml-2 font-medium", s.strong ? "text-approve" : "text-hold")}>{s.strong ? "strong match" : "partial match"}</span>
            </span>
            <span className="figures text-ink-3">fit {s.score}/100</span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-approve-tint">
            <div className="h-full rounded-full bg-approve" style={{ width: `${s.score}%` }} />
          </div>
          <p className="figures mt-1.5 text-ink-2">
            {s.lines_matched} lines match, rates within tolerance {s.rates_within_tolerance}, quantities within the open balance {s.quantities_within_open_balance}
          </p>
        </li>
      ))}
    </ul>
  );
}
