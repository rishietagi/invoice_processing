"use client";

import { useState } from "react";
import { api, type RunDetail } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

interface Suggestion {
  po_number: string;
  strong: boolean;
  lines_matched: string;
  rates_within_tolerance: string;
  quantities_within_open_balance: string;
}

/** A person resolves a held invoice. The system's verdict is kept; the reviewer's decision and note
 *  become the final outcome in the audit trail. Approving still goes through the PO balance check. */
export function ReviewPanel({ detail, onDone }: { detail: RunDetail; onDone: () => void }) {
  const po = detail.stages.find((s) => s.code === "S6");
  const suggestions = ((po?.output?.suggestions as Suggestion[] | undefined) ?? []).filter(Boolean);
  const needsPo = !detail.invoice?.po_number;

  // Rendered only in the browser (after the run detail loads), so localStorage is available here.
  const [reviewer, setReviewer] = useState(() =>
    typeof window === "undefined" ? "" : localStorage.getItem("reviewer-name") ?? "",
  );
  const [note, setNote] = useState("");
  const [chosenPo, setChosenPo] = useState<string>(suggestions[0]?.po_number ?? "");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);

  async function act(action: "approve" | "reject" | "confirm_po") {
    if (!reviewer.trim() || !note.trim()) {
      setError("Add your name and a note first. Both are saved in the audit trail.");
      return;
    }
    setBusy(action);
    setError(null);
    localStorage.setItem("reviewer-name", reviewer.trim());
    try {
      const res = await api.review(detail.run.id, {
        action, reviewer, note, ...(action === "confirm_po" ? { po_number: chosenPo } : {}),
      });
      setResult(res.final_outcome === "pending_review"
        ? `${res.message} ${res.recheck.map((r) => r.message).join(" ")}`
        : res.message);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The review could not be saved.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-labelledby="review-heading" className="mt-6 rounded-md border border-rule bg-sheet p-5">
      <h3 id="review-heading" className="font-semibold text-ink">Resolve this hold</h3>
      <p className="mt-1 text-sm text-ink-2">
        Your decision is recorded next to the system&apos;s verdict, with your note. Approving still checks the PO balance.
      </p>

      {needsPo && (
        <fieldset className="mt-4">
          <legend className="text-sm font-medium text-ink">Which purchase order is this for?</legend>
          {suggestions.length === 0 ? (
            <p className="mt-2 text-sm text-ink-2">No open PO from this vendor matches these lines. Reject it, or ask the buyer for the PO.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {suggestions.map((s) => (
                <li key={s.po_number}>
                  <label
                    className={cn(
                      "flex cursor-pointer items-start gap-3 rounded-md border px-3 py-2.5 text-sm",
                      chosenPo === s.po_number ? "border-ink bg-paper" : "border-rule",
                    )}
                  >
                    <input
                      type="radio"
                      name="po"
                      value={s.po_number}
                      checked={chosenPo === s.po_number}
                      onChange={() => setChosenPo(s.po_number)}
                      className="mt-1 accent-[var(--ink)]"
                    />
                    <span>
                      <span className="font-medium text-ink">{s.po_number}</span>
                      <span className="text-ink-2"> {s.strong ? "strong match" : "partial match"}</span>
                      <span className="mt-0.5 block text-ink-2">
                        {s.lines_matched} lines match, rates within tolerance {s.rates_within_tolerance},
                        quantities within the open balance {s.quantities_within_open_balance}
                      </span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
        </fieldset>
      )}

      <div className="mt-4 grid gap-4 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]">
        <div>
          <Label htmlFor="reviewer">Your name</Label>
          <Input id="reviewer" value={reviewer} onChange={(e) => setReviewer(e.target.value)} className="mt-1.5 bg-paper" autoComplete="name" />
        </div>
        <div>
          <Label htmlFor="note">Note for the audit trail</Label>
          <Textarea
            id="note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={2}
            placeholder={needsPo ? "e.g. Vendor confirmed by email this is the December box order" : "e.g. Called the number on file; vendor confirmed the change"}
            className="mt-1.5 bg-paper"
          />
        </div>
      </div>

      {error && <p role="alert" className="mt-3 text-sm text-reject">{error}</p>}
      {result && <p role="status" className="mt-3 text-sm text-ink">{result}</p>}

      <div className="mt-4 flex flex-wrap gap-3">
        {needsPo ? (
          <button
            type="button"
            onClick={() => act("confirm_po")}
            disabled={busy !== null || !chosenPo}
            className="inline-flex h-9 items-center rounded-md bg-ink px-4 text-sm font-medium text-sheet hover:bg-ink/90 disabled:opacity-60"
          >
            {busy === "confirm_po" ? "Re-checking…" : `Confirm ${chosenPo || "PO"} and re-check`}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => act("approve")}
            disabled={busy !== null}
            className="inline-flex h-9 items-center rounded-md bg-approve px-4 text-sm font-medium text-sheet hover:bg-approve/90 disabled:opacity-60"
          >
            {busy === "approve" ? "Approving…" : "Approve for payment"}
          </button>
        )}
        <button
          type="button"
          onClick={() => act("reject")}
          disabled={busy !== null}
          className="inline-flex h-9 items-center rounded-md border border-reject px-4 text-sm font-medium text-reject hover:bg-reject-tint disabled:opacity-60"
        >
          {busy === "reject" ? "Rejecting…" : "Reject"}
        </button>
      </div>
    </section>
  );
}
