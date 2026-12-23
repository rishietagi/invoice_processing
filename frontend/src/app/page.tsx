"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Check, FileUp, Mail, ScanLine } from "lucide-react";
import { api, rupees, type Sample, type Verdict } from "@/lib/api";
import { cn } from "@/lib/utils";

const MAX_MB = 4;

const CHECKS = [
  "Prices and quantities match the purchase order",
  "The vendor is known and the bank account matches our records",
  "It isn't a copy of an invoice we've already paid",
  "Totals and GST add up",
];

// Not built yet. Shown so the reviewer can see where this goes next (PLAN.md "Parked ideas").
const FUTURE_SCOPE = [
  ["Read invoices from email", "Watch the AP inbox and check each PDF attachment as it arrives, no upload needed."],
  ["Three-way match", "Check what was billed against the goods receipt (what actually arrived), not only the PO."],
  ["Approval limits", "Invoices above a set amount need a manager's sign-off as well."],
  ["Fix a misread field", "A reviewer corrects a field the AI misread, with a note, and every rule runs again."],
  ["Second read for scans", "Two independent AI reads of a scan must agree before anything is trusted."],
  ["Queue and worker", "Move checking off the web request onto a job queue for high volume."],
] as const;

const EXPECT: Record<Sample["expected"], Verdict> = { Approve: "approve", Hold: "hold", Reject: "reject" };

type EdgeCase = {
  name: string;
  risk: string;
  behaviour: string;
  expected: Sample["expected"];
  // `after` names a prepared invoice that must be approved first; its number is worked out below.
  files: { file: string; label: string; after?: string }[];
};

const CLEAN_APEX = "01_happy_path_apex_INV-0042.pdf";
const SPLIT_PART_1 = "04_split1_brightline_BIT-2026-0311.pdf";

// The four edge cases this build is designed around (DECISIONS.md D-008), each with its test file.
const EDGE_CASES: EdgeCase[] = [
  {
    name: "Disguised duplicate",
    risk: "Paying the same invoice twice, the most common way AP loses money.",
    behaviour: "The same invoice re-sent as “INV42” instead of “INV-0042” is rejected. A re-bill of the identical amount under a new number is held for a person to compare.",
    expected: "Reject",
    files: [
      { file: "02_dup_disguised_apex_INV42.pdf", label: "Re-sent as INV42", after: CLEAN_APEX },
      { file: "03_dup_suspect_apex_AOS-2026-118.pdf", label: "Same amount, new number", after: CLEAN_APEX },
    ],
  },
  {
    name: "Split invoices that overrun the PO",
    risk: "Each invoice looks fine on its own, but together they bill more than was ordered.",
    behaviour: "The second delivery is held: 60 laptops billed when only 40 are left on the PO.",
    expected: "Hold",
    files: [{ file: "05_split2_brightline_BIT-2026-0329.pdf", label: "Second delivery", after: SPLIT_PART_1 }],
  },
  {
    name: "Scanned invoice with no PO number",
    risk: "Paying for something nobody authorised, from a document a computer cannot read as text.",
    behaviour: "The scan is read, then held under “No PO, no pay”. The likely PO is suggested with its evidence for a person to confirm.",
    expected: "Hold",
    files: [{ file: "06_scan_no_po_kaveri_KPI-1187.pdf", label: "Scanned, no PO" }],
  },
  {
    name: "Bank details changed",
    risk: "Paying a fraudster who copied a genuine invoice and changed only the bank account.",
    behaviour: "Held even though every other check passes. The next step is to call the vendor on the number already on file.",
    expected: "Hold",
    files: [{ file: "07_bank_change_orbit_ORB-WH-2026-112.pdf", label: "New bank account" }],
  },
];

// Files already shown as edge cases are left out of the prepared list, so nothing appears twice.
const EDGE_FILES = new Set(EDGE_CASES.flatMap((e) => e.files.map((f) => f.file)));

const TAG: Record<Sample["expected"], string> = {
  Approve: "bg-approve-tint text-approve",
  Hold: "bg-hold-tint text-hold",
  Reject: "bg-reject-tint text-reject",
};

export default function CheckInvoicePage() {
  const router = useRouter();
  const [samples, setSamples] = useState<Sample[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  // Navigation runs in a transition, and `busy` is cleared inside it. Next.js keeps this page's state
  // when you come back to it, so it must never be left in an "uploading" state.
  const [navigating, startNavigation] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [showFuture, setShowFuture] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.samples().then((r) => setSamples(r.items.filter((s) => !EDGE_FILES.has(s.file)))).catch((e) => setError(e.message));
  }, []);

  function needs(after: string | undefined) {
    if (!after) return null;
    const n = samples ? samples.findIndex((s) => s.file === after) + 1 : 0;
    return n > 0 ? `Run prepared invoice ${n} first` : "Run its prepared invoice first";
  }

  async function start(key: string, create: () => Promise<{ id: number }>) {
    setBusy(key);
    setError(null);
    try {
      const { id } = await create();
      startNavigation(() => {
        setBusy(null);
        router.push(`/runs/${id}`);
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "The invoice could not be submitted.");
      setBusy(null);
    }
  }

  function onFile(file: File | undefined) {
    if (!file) return;
    if (file.type && file.type !== "application/pdf") {
      setError(`${file.name} is not a PDF. Choose a PDF invoice.`);
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`${file.name} is larger than ${MAX_MB} MB. Choose a smaller file.`);
      return;
    }
    start("upload", () => api.upload(file));
  }

  return (
    <main className="mx-auto w-full max-w-[1280px] px-4 sm:px-6">
      {/* ---- hero ------------------------------------------------------------------------ */}
      <section className="grid items-center gap-12 py-12 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:py-16">
        <div className="max-w-[40rem]">
          <h1 className="font-display text-[2.6rem] font-medium leading-[1.08] text-ink sm:text-[3.4rem]">
            Check a supplier invoice before you pay it.
          </h1>
          <p className="mt-5 max-w-[34rem] text-lg leading-relaxed text-ink-2">
            Upload a PDF invoice. It gets compared with the purchase order and the vendor&apos;s records, then
            approved, held for someone to look at, or rejected. AI is used only to read the document. The
            decision comes from fixed rules, and each rule shows what it checked.
          </p>
          <ul className="mt-6 grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {CHECKS.map((c) => (
              <li key={c} className="flex gap-2 text-sm text-ink">
                <Check aria-hidden className="mt-0.5 size-4 shrink-0 text-approve" strokeWidth={2.5} />
                {c}
              </li>
            ))}
          </ul>
          <p className="mt-6 max-w-[34rem] text-sm text-ink-2">
            <span className="font-semibold text-ink">Future scope:</span> reading invoices straight from the AP
            email inbox, and three-way matching against goods receipts.
          </p>
        </div>

        <div>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              onFile(e.dataTransfer.files?.[0]);
            }}
            className={cn(
              "flex flex-col items-start gap-4 rounded-lg border-2 border-dashed p-7 transition-colors",
              dragging ? "border-ink bg-sheet" : "border-rule-strong bg-sheet/70",
            )}
          >
            <span className="flex size-11 shrink-0 items-center justify-center rounded-full bg-paper text-ink">
              <FileUp aria-hidden className="size-5" />
            </span>
            <span className="flex-1">
              <span className="block font-semibold text-ink">Drop a PDF invoice here</span>
              <span className="block text-sm text-ink-2">Text PDFs and scans both work, up to {MAX_MB} MB.</span>
            </span>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => input.current?.click()}
                disabled={busy !== null || navigating}
                className="inline-flex h-10 items-center justify-center rounded-md bg-ink px-5 text-sm font-semibold text-sheet transition-colors hover:bg-ink/90 disabled:opacity-60"
              >
                {busy === "upload" ? "Uploading…" : navigating ? "Opening…" : "Choose a file"}
              </button>
              <button
                type="button"
                aria-expanded={showFuture}
                aria-controls="future-scope"
                onClick={() => setShowFuture((v) => !v)}
                className="inline-flex h-10 items-center gap-2 rounded-md border border-rule-strong bg-sheet px-4 text-sm font-medium text-ink-2 hover:border-ink hover:text-ink"
              >
                <Mail aria-hidden className="size-4" />
                Read from email inbox
                <span className="rounded-full bg-rule px-2 py-0.5 text-[11px] font-semibold text-ink-2">Future scope</span>
              </button>
            </div>
            <input ref={input} type="file" accept="application/pdf" className="sr-only" onChange={(e) => onFile(e.target.files?.[0])} />
          </div>
          {showFuture && (
            <div id="future-scope" className="mt-4 rounded-lg border border-rule bg-sheet p-5">
              <p className="text-sm font-semibold text-ink">Not built yet. These are the next steps:</p>
              <ul className="mt-3 space-y-2.5">
                {FUTURE_SCOPE.map(([title, text]) => (
                  <li key={title} className="text-sm">
                    <span className="font-medium text-ink">{title}.</span> <span className="text-ink-2">{text}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {error && (
            <p role="alert" className="mt-4 border-l-2 border-reject pl-3 text-sm text-reject">
              {error}
            </p>
          )}
        </div>
      </section>

      {/* ---- edge cases -------------------------------------------------------------------- */}
      <section aria-labelledby="edge-heading" className="border-t border-rule py-12">
        <h2 id="edge-heading" className="font-display text-[1.75rem] font-medium text-ink">Edge cases it handles</h2>
        <p className="mt-1 max-w-[46rem] text-ink-2">
          Four situations where money actually leaks, each caught by a different check. Download a test file to drop
          in yourself, or run it here.
        </p>
        <ol className="mt-6 border-t border-rule">
          {EDGE_CASES.map((edge, i) => (
            <li key={edge.name} className="grid gap-x-8 gap-y-3 border-b border-rule py-5 last:border-b-0 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)_minmax(0,5fr)]">
              <div>
                <p className="flex items-baseline gap-3">
                  <span className="figures text-sm text-ink-3">{i + 1}</span>
                  <span className="font-display text-xl font-medium text-ink">{edge.name}</span>
                </p>
                <p className="mt-1 pl-6 text-sm text-ink-2">{edge.risk}</p>
              </div>
              <div className="pl-6 lg:pl-0">
                <p className="text-sm text-ink">{edge.behaviour}</p>
                <span className={cn("mt-2 inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold", TAG[edge.expected])}>
                  Expected: {edge.expected === "Hold" ? "On hold" : edge.expected}
                </span>
              </div>
              <ul className="space-y-2.5 pl-6 lg:pl-0">
                {edge.files.map((f) => (
                  <li key={f.file} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="min-w-0 flex-1 text-sm text-ink">
                      {f.label}
                      {f.after && <span className="block text-xs text-ink-2">{needs(f.after)}</span>}
                    </span>
                    <a
                      href={api.sampleUrl(f.file)}
                      download={f.file}
                      className="inline-flex h-8 items-center rounded-md border border-rule-strong bg-sheet px-3 text-xs font-semibold text-ink hover:border-ink"
                    >
                      Download PDF
                    </a>
                    <button
                      type="button"
                      disabled={busy !== null || navigating}
                      onClick={() => start(f.file, () => api.runSample(f.file))}
                      className="inline-flex h-8 items-center rounded-md bg-ink px-3 text-xs font-semibold text-sheet hover:bg-ink/90 disabled:opacity-60"
                    >
                      {busy === f.file ? "Starting…" : "Run it"}
                    </button>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      </section>

      {/* ---- prepared invoices ----------------------------------------------------------- */}
      <section aria-labelledby="samples-heading" className="border-t border-rule py-12">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="samples-heading" className="font-display text-[1.75rem] font-medium text-ink">
              Prepared invoices
            </h2>
            <p className="mt-1 max-w-[46rem] text-ink-2">
              Other situations it handles, the kind an accounts-payable team meets every week. Each can be run at
              any time. Two of the edge cases above build on invoices 1 and 2, so run those first.
            </p>
          </div>
        </div>

        <ul className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {samples === null && !error && <li className="text-sm text-ink-2">Loading prepared invoices…</li>}
          {samples?.map((s, i) => (
            <li key={s.file}>
              <button
                type="button"
                disabled={busy !== null || navigating}
                onClick={() => start(s.file, () => api.runSample(s.file))}
                className="slip group flex h-full w-full flex-col text-left disabled:opacity-60"
              >
                <span aria-hidden className="perforation" />
                <span className="flex flex-1 flex-col px-5 pb-5 pt-4">
                  <span className="flex items-center justify-between">
                    <span className="figures flex size-7 items-center justify-center rounded-full border border-rule-strong text-xs font-semibold text-ink-2">
                      {i + 1}
                    </span>
                    {s.scanned && (
                      <span className="inline-flex items-center gap-1 text-xs text-ink-2">
                        <ScanLine aria-hidden className="size-3.5" /> Scanned
                      </span>
                    )}
                  </span>
                  <span className="mt-4 font-display text-xl font-medium leading-snug text-ink">{s.title}</span>
                  <span className="mt-1.5 flex-1 text-sm leading-relaxed text-ink-2">{s.scenario}</span>
                  <span className="mt-4 border-t border-dashed border-rule-strong pt-3 text-xs text-ink-2">
                    {s.vendor}
                    <span className="block">Invoice {s.invoice_number ?? "without a number"}</span>
                  </span>
                  <span className="mt-3 flex flex-wrap items-end justify-between gap-x-3 gap-y-2">
                    <span className="figures font-display text-lg text-ink">{rupees(s.total)}</span>
                    {busy === s.file ? (
                      <span className="text-xs text-ink-2">Starting…</span>
                    ) : (
                      <span
                        className={cn(
                          "whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold",
                          EXPECT[s.expected] === "approve" && "bg-approve-tint text-approve",
                          EXPECT[s.expected] === "hold" && "bg-hold-tint text-hold",
                          EXPECT[s.expected] === "reject" && "bg-reject-tint text-reject",
                        )}
                      >
                        Expected: {s.expected === "Hold" ? "On hold" : s.expected === "Approve" ? "Approve" : "Reject"}
                      </span>
                    )}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
