"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { api, formatDate, rupees, VERDICT_LABEL, type RunDetail, type Stage } from "@/lib/api";
import { useRunStream } from "@/hooks/use-run-stream";
import { RuleLine, StageList } from "@/components/stage-list";
import { InvoiceRead } from "@/components/invoice-read";
import { ReviewPanel } from "@/components/review-panel";
import { Linkified } from "@/components/linkified";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

const TONE = {
  approve: { text: "text-approve", border: "border-approve" },
  hold: { text: "text-hold", border: "border-hold-ink" },
  reject: { text: "text-reject", border: "border-reject" },
} as const;

function checkCounts(stages: Stage[]) {
  const rules = stages.filter((s) => ["S3", "S4", "S5", "S6", "S7"].includes(s.code)).flatMap((s) => s.rules);
  const decisive = rules.filter((r) => r.outcome === "pass" || r.outcome === "hold" || r.outcome === "reject");
  return { passed: decisive.filter((r) => r.outcome === "pass").length, total: decisive.length };
}

export function RunView() {
  const { id } = useParams<{ id: string }>();
  const stream = useRunStream(id);
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [missing, setMissing] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  // Once the run has finished, load the full record: what was read, the ledger, reviews.
  // Load the full record immediately (in parallel with the replay), again when a live run finishes,
  // and after a review. The verdict is only shown once this record is complete, so an invoice a
  // reviewer has already approved never flashes "On hold" first.
  useEffect(() => {
    api.run(id)
      .then(setDetail)
      .catch((e: Error) => (/not found/i.test(e.message) ? setMissing(true) : setDetail(null)));
  }, [stream.done, id, reloadKey]);

  const detailReady = detail?.run.status === "completed";
  const run = detailReady ? detail!.run : stream.run;
  const invoice = detailReady ? detail!.invoice : undefined;
  const verdict = run?.system_verdict ?? null;
  const lastReview = detail?.reviews.at(-1);
  const reviewed = !!lastReview && run?.final_outcome !== "pending_review";
  const finalVerdict = run?.final_outcome === "approved" ? "approve" : run?.final_outcome === "rejected" ? "reject" : "hold";
  const shownVerdict = reviewed ? finalVerdict : verdict;

  const settled = Object.values(stream.stages).filter((s) => s.status !== "pending" && s.status !== "running");
  const total = stream.order.length || 11;
  const running = Object.values(stream.stages).find((s) => s.status === "running");
  const counts = checkCounts(Object.values(stream.stages));
  // The core principle, measured: the rules decide in milliseconds, the AI only spends time reading.
  const ms = (codes: string[]) => codes.reduce((t, c) => t + (stream.stages[c]?.duration_ms ?? 0), 0);
  const rulesMs = ms(["S3", "S4", "S5", "S6", "S7"]);
  const aiMs = ms(["S2", "S9"]);
  const fmtMs = (v: number) => (v < 1 ? "<1 ms" : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`);

  if (missing) {
    return (
      <main className="mx-auto w-full max-w-[1280px] px-4 py-16 sm:px-6">
        <h1 className="font-display text-[2.1rem] font-medium text-ink">This invoice isn&apos;t in the history</h1>
        <p className="mt-3 max-w-[56ch] text-ink-2">
          There is no run {id ? `RUN-${String(id).padStart(4, "0")}` : ""}. The history may have been cleared, or the link is out of date.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href="/history" className="inline-flex h-10 items-center rounded-md bg-ink px-5 text-sm font-semibold text-sheet hover:bg-ink/90">
            Go to History
          </Link>
          <Link href="/" className="inline-flex h-10 items-center rounded-md border border-rule-strong bg-sheet px-5 text-sm font-semibold text-ink hover:border-ink">
            Check an invoice
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto grid w-full max-w-[1280px] gap-10 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-14">
      {/* ---- the invoice itself ----------------------------------------------------------- */}
      <section aria-label="Invoice" className="lg:sticky lg:top-24 lg:self-start">
        <Link href="/history" className="mb-4 inline-flex items-center gap-1.5 text-sm text-ink-2 hover:text-ink">
          <ArrowLeft aria-hidden className="size-4" /> All invoices
        </Link>
        <figure className="relative overflow-hidden rounded-[3px] bg-sheet shadow-[0_0_0_1px_var(--rule),0_2px_0_var(--rule),0_24px_48px_-28px_rgb(28_37_65/0.45)]">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={api.previewUrl(id)} alt={`First page of ${run?.file_name ?? "the invoice"}`} className="block w-full" />
        </figure>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm text-ink-2">
          <span className="truncate">
            {run?.file_name}
            {detail?.run.is_scanned != null && <>, {detail.run.is_scanned ? "scanned image" : "text PDF"}</>}
          </span>
          <a href={api.fileUrl(id)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 hover:text-ink">
            Open the original <ExternalLink aria-hidden className="size-3.5" />
          </a>
        </div>
      </section>

      {/* ---- what happened -------------------------------------------------------------- */}
      <section aria-label="Checks and decision" className="min-w-0">
        <header className="border-b border-rule pb-6">
          <p className="figures text-sm text-ink-2">
            {run?.display_id ?? "Loading"}
            {run && <>, received {formatDate(run.created_at, true)}</>}
          </p>
          <div className="mt-1 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
            <h1 className="min-w-0 font-display text-[2.1rem] font-medium leading-tight text-ink">
              {invoice?.vendor?.name ?? invoice?.vendor_name_raw ?? run?.file_name ?? "Invoice"}
            </h1>
            {invoice?.total && <p className="figures font-display text-[2.1rem] font-medium leading-tight text-ink">{rupees(invoice.total)}</p>}
          </div>
          {invoice && (
            <p className="mt-1 text-sm text-ink-2">
              Invoice {invoice.invoice_number ?? "without a number"}, dated {formatDate(invoice.invoice_date)}
              {invoice.po_number ? `, against ${invoice.po_number}` : ", no PO quoted"}
            </p>
          )}
        </header>

        {/* Verdict, or live progress while checking */}
        <div aria-live="polite" className="py-6">
          {!stream.done ? (
            <div>
              <p className="font-display text-2xl text-ink">{stream.error ? "Connection lost" : "Checking the invoice"}</p>
              <p className="mt-1 text-sm text-ink-2">
                {stream.error ?? (running ? `${running.name}…` : stream.run ? "Starting…" : "Connecting…")}
              </p>
              <div className="mt-4 flex items-center gap-3">
                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-rule">
                  <div
                    className="progress-sheen h-full rounded-full bg-ink transition-[width] duration-500"
                    style={{ width: `${Math.max(4, (settled.length / total) * 100)}%` }}
                  />
                </div>
                <span className="figures text-xs text-ink-2">{settled.length} of {total}</span>
              </div>
            </div>
          ) : !detailReady ? (
            <p className="text-sm text-ink-2">Loading the decision…</p>
          ) : run && verdict && shownVerdict ? (
            <div className={cn("border-l-[3px] pl-5", TONE[shownVerdict].border)}>
              {reviewed && lastReview ? (
                <>
                  <h2 className={cn("font-display text-[2rem] font-medium leading-tight", TONE[finalVerdict].text)}>
                    {run.final_outcome === "approved" ? "Approved" : "Rejected"} by {lastReview.reviewer}
                  </h2>
                  <p className="mt-2 max-w-[60ch] text-[1.05rem] text-ink">“{lastReview.note}”</p>
                  {run.explanation && (
                    <p className="mt-3 max-w-[60ch] text-sm text-ink-2">
                      <span className="font-semibold text-ink">The system had put it on hold: </span>
                      <Linkified text={run.explanation} />
                    </p>
                  )}
                </>
              ) : (
                <>
                  <h2 className={cn("font-display text-[2rem] font-medium leading-tight", TONE[verdict].text)}>{VERDICT_LABEL[verdict]}</h2>
                  {run.explanation && (
                    <p className="mt-2 max-w-[60ch] text-[1.05rem] leading-relaxed text-ink">
                      <Linkified text={run.explanation} />
                    </p>
                  )}
                </>
              )}
              {run.next_action && (
                <p className="mt-3 max-w-[60ch] text-sm text-ink-2">
                  <span className="font-semibold text-ink">Next step: </span>
                  <Linkified text={run.next_action} />
                </p>
              )}

              <dl className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-md border border-rule bg-rule sm:grid-cols-4">
                {[
                  ["Purchase order", invoice?.po_number ?? "None quoted"],
                  ["Checks passed", counts.total ? `${counts.passed} of ${counts.total}` : "–"],
                  ["Rules took", fmtMs(rulesMs)],
                  ["AI reading took", fmtMs(aiMs)],
                ].map(([label, value]) => (
                  <div key={label} className="bg-sheet px-3 py-2.5">
                    <dt className="text-xs text-ink-2">{label}</dt>
                    <dd className="figures mt-0.5 font-semibold text-ink">{value}</dd>
                  </div>
                ))}
              </dl>

              {detail && run.final_outcome === "pending_review" && (
                <ReviewPanel detail={detail} onDone={() => setReloadKey((k) => k + 1)} />
              )}
            </div>
          ) : null}
        </div>

        <Tabs defaultValue="checks">
          {/* Tighter on phones so all three tabs fit a 360 px screen without sideways scrolling. */}
          <TabsList variant="line" className="w-full justify-start gap-0 border-b border-rule sm:gap-1">
            <TabsTrigger value="checks" className="flex-none px-1.5 sm:px-3">The checks</TabsTrigger>
            <TabsTrigger value="read" className="flex-none px-1.5 sm:px-3" disabled={!invoice}>What was read</TabsTrigger>
            <TabsTrigger value="trail" className="flex-none px-1.5 sm:px-3" disabled={!detail}>Ledger and reviews</TabsTrigger>
          </TabsList>
          <TabsContent value="checks" className="pt-4">
            <StageList order={stream.order} stages={stream.stages} done={stream.done} verdict={verdict} />
          </TabsContent>
          <TabsContent value="read" className="pt-4">
            {invoice && detail && <InvoiceRead invoice={invoice} detail={detail} />}
          </TabsContent>
          <TabsContent value="trail" className="pt-4">
            {detail && <Trail detail={detail} />}
          </TabsContent>
        </Tabs>
      </section>
    </main>
  );
}

function Trail({ detail }: { detail: RunDetail }) {
  return (
    <div className="space-y-8">
      <section>
        <h3 className="font-display text-lg text-ink">PO ledger entries</h3>
        {detail.ledger.length === 0 ? (
          <p className="mt-2 text-sm text-ink-2">Nothing was drawn from a purchase order for this invoice.</p>
        ) : (
          <table className="mt-3 w-full text-sm">
            <thead>
              <tr className="border-b border-rule text-left text-ink-2">
                <th className="py-2 font-medium">PO line</th>
                <th className="py-2 font-medium">Item</th>
                <th className="py-2 text-right font-medium">Quantity</th>
                <th className="py-2 text-right font-medium">Value</th>
                <th className="py-2 pl-4 font-medium">Posted by</th>
              </tr>
            </thead>
            <tbody>
              {detail.ledger.map((row, i) => (
                <tr key={i} className="border-b border-rule">
                  <td className="py-2 text-ink">{row.po_number} line {row.po_line}</td>
                  <td className="py-2 text-ink-2">{row.description}</td>
                  <td className="figures py-2 text-right">{Number(row.quantity).toLocaleString("en-IN")}</td>
                  <td className="figures py-2 text-right">{rupees(row.value)}</td>
                  <td className="py-2 pl-4 text-ink-2">{row.posted_by === "system" ? "System" : row.posted_by}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section>
        <h3 className="font-display text-lg text-ink">Reviews</h3>
        {detail.reviews.length === 0 ? (
          <p className="mt-2 text-sm text-ink-2">No one has reviewed this invoice.</p>
        ) : (
          <ul className="mt-3 border-t border-rule">
            {detail.reviews.map((r, i) => (
              <li key={i} className="border-b border-rule py-3 text-sm">
                <p className="text-ink">
                  <span className="font-semibold">{r.reviewer}</span>{" "}
                  {r.action === "approve" ? "approved it" : r.action === "reject" ? "rejected it" : `confirmed ${r.po_number}`}
                  <span className="text-ink-2">, {formatDate(r.at, true)}</span>
                </p>
                <p className="mt-1 text-ink-2">“{r.note}”</p>
              </li>
            ))}
          </ul>
        )}
      </section>
      {detail.review_checks.length > 0 && (
        <section>
          <h3 className="font-display text-lg text-ink">Re-checked after the reviewer confirmed the PO</h3>
          <p className="mt-1 text-sm text-ink-2">Every check ran again against the confirmed PO before anything was approved.</p>
          <ul className="mt-2">
            {detail.review_checks
              .filter((r) => r.outcome !== "info")
              .map((r, i) => (
                <RuleLine key={`${r.code}-${i}`} rule={{ ...r, message: r.message.replace(/^\[Re-check against [^\]]+\]\s*/, "") }} />
              ))}
          </ul>
        </section>
      )}
    </div>
  );
}
