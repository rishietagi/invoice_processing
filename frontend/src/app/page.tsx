"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, FileUp, ScanLine } from "lucide-react";
import { api, rupees, type Sample, type Verdict } from "@/lib/api";
import { cn } from "@/lib/utils";

const MAX_MB = 4;

const CHECKS = [
  "Matches its purchase order, line by line",
  "Comes from a known vendor, paid to the account on file",
  "Has not been paid before, under any number",
  "Totals and GST add up to the rupee",
];

const EXPECT: Record<Sample["expected"], Verdict> = { Approve: "approve", Hold: "hold", Reject: "reject" };

export default function CheckInvoicePage() {
  const router = useRouter();
  const [samples, setSamples] = useState<Sample[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.samples().then((r) => setSamples(r.items)).catch((e) => setError(e.message));
  }, []);

  async function start(key: string, create: () => Promise<{ id: number }>) {
    setBusy(key);
    setError(null);
    try {
      const { id } = await create();
      router.push(`/runs/${id}`);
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
            Every supplier invoice, checked before it&apos;s paid.
          </h1>
          <p className="mt-5 max-w-[34rem] text-lg leading-relaxed text-ink-2">
            Drop in an invoice and watch it go through eleven checks. The AI only reads the page. Every
            decision comes from your rules, with the evidence shown.
          </p>
          <ul className="mt-6 grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {CHECKS.map((c) => (
              <li key={c} className="flex gap-2 text-sm text-ink">
                <Check aria-hidden className="mt-0.5 size-4 shrink-0 text-approve" strokeWidth={2.5} />
                {c}
              </li>
            ))}
          </ul>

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
            <button
              type="button"
              onClick={() => input.current?.click()}
              disabled={busy !== null}
              className="inline-flex h-10 items-center justify-center rounded-md bg-ink px-5 text-sm font-semibold text-sheet transition-colors hover:bg-ink/90 disabled:opacity-60"
            >
              {busy === "upload" ? "Uploading…" : "Choose a file"}
            </button>
            <input ref={input} type="file" accept="application/pdf" className="sr-only" onChange={(e) => onFile(e.target.files?.[0])} />
          </div>
          {error && (
            <p role="alert" className="mt-4 border-l-2 border-reject pl-3 text-sm text-reject">
              {error}
            </p>
          )}
        </div>
      </section>

      {/* ---- prepared invoices ----------------------------------------------------------- */}
      <section aria-labelledby="samples-heading" className="border-t border-rule py-12">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="samples-heading" className="font-display text-[1.75rem] font-medium text-ink">
              Or try a prepared invoice
            </h2>
            <p className="mt-1 max-w-[46rem] text-ink-2">
              Seven situations an accounts-payable team meets every week. Run them in order: later ones depend
              on what the earlier ones approved.
            </p>
          </div>
        </div>

        <ul className="mt-8 grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
          {samples === null && !error && <li className="text-sm text-ink-2">Loading prepared invoices…</li>}
          {samples?.map((s, i) => (
            <li key={s.file}>
              <button
                type="button"
                disabled={busy !== null}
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
                  <span className="mt-3 flex items-end justify-between gap-3">
                    <span className="figures font-display text-lg text-ink">{rupees(s.total)}</span>
                    {busy === s.file ? (
                      <span className="text-xs text-ink-2">Starting…</span>
                    ) : (
                      <span
                        className={cn(
                          "rounded-full px-2.5 py-0.5 text-xs font-semibold",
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
