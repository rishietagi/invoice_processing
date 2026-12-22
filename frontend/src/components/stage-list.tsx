"use client";

import { useState } from "react";
import {
  Archive, Check, ChevronDown, Copy, FileCheck2, FileSearch, Gavel, Info, Landmark, ListChecks,
  MessageSquareText, Minus, ReceiptText, Scale, ScanText, TriangleAlert, X,
} from "lucide-react";
import { humanize, type Rule, type RuleOutcome, type Stage, type Verdict } from "@/lib/api";
import { Linkified } from "@/components/linkified";
import { RuleEvidence } from "@/components/stage-evidence";
import { cn } from "@/lib/utils";

/* The 11 stages as an audit trail: three phases, a rail that fills as checks complete, an icon per
   check, "AI" on the only two AI steps, and the time each took (AI in seconds, rules in milliseconds). */

const META: Record<string, { icon: typeof Check; ai?: boolean }> = {
  S0: { icon: FileCheck2 },
  S1: { icon: ScanText },
  S2: { icon: FileSearch, ai: true },
  S3: { icon: ListChecks },
  S4: { icon: Landmark },
  S5: { icon: Copy },
  S6: { icon: ReceiptText },
  S7: { icon: Scale },
  S8: { icon: Gavel },
  S9: { icon: MessageSquareText, ai: true },
  S10: { icon: Archive },
};

const PHASES = [
  { title: "Reading the invoice", codes: ["S0", "S1", "S2"] },
  { title: "Checking it", codes: ["S3", "S4", "S5", "S6", "S7"] },
  { title: "Deciding", codes: ["S8", "S9", "S10"] },
];

const STATUS_TEXT: Record<Stage["status"], string> = {
  pending: "Waiting",
  running: "Checking",
  passed: "Passed",
  flagged: "Needs attention",
  failed: "Failed",
  skipped: "Not run",
};

function sentence(text: string): string {
  const t = text.trim();
  return /[.!?]$/.test(t) ? t : `${t}.`;
}

function duration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "";
  if (ms < 1) return "<1 ms";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

/** The Decide stage itself always "succeeds"; its marker shows the verdict it reached instead. */
function markFor(code: string, status: Stage["status"], verdict: Verdict | null): Stage["status"] {
  if (code === "S8" && status === "passed" && verdict) {
    return verdict === "approve" ? "passed" : verdict === "reject" ? "failed" : "flagged";
  }
  return status;
}

function Marker({ code, status }: { code: string; status: Stage["status"] }) {
  const Icon = META[code]?.icon ?? Check;
  return (
    <span
      className={cn(
        "relative z-10 flex size-9 items-center justify-center rounded-full border-2 bg-sheet transition-colors",
        status === "passed" && "border-approve text-approve",
        status === "flagged" && "border-hold-ink bg-hold-ink text-sheet",
        status === "failed" && "border-reject bg-reject text-sheet",
        status === "running" && "border-ink text-ink",
        status === "skipped" && "border-dashed border-rule-strong text-ink-3",
        status === "pending" && "border-rule text-ink-3",
      )}
    >
      {status === "running" && <span aria-hidden className="running-ring absolute inset-[-5px] rounded-full border-2 border-ink/30" />}
      <Icon aria-hidden className="size-4" strokeWidth={2} />
    </span>
  );
}

const RULE_STYLE: Record<RuleOutcome, { icon: typeof Check; className: string; label: string }> = {
  pass: { icon: Check, className: "text-approve", label: "Passed" },
  info: { icon: Info, className: "text-ink-3", label: "Note" },
  hold: { icon: TriangleAlert, className: "text-hold", label: "Hold" },
  reject: { icon: X, className: "text-reject", label: "Reject" },
  skipped: { icon: Minus, className: "text-ink-3", label: "Skipped" },
};

export function RuleLine({ rule }: { rule: Rule }) {
  const style = RULE_STYLE[rule.outcome];
  const Icon = style.icon;
  return (
    <li className="grid grid-cols-[1.25rem_minmax(0,1fr)] gap-2 py-2 text-sm">
      <Icon aria-label={style.label} className={cn("mt-0.5 size-4", style.className)} strokeWidth={2.25} />
      <div className="min-w-0">
        <p className={cn(rule.outcome === "hold" || rule.outcome === "reject" ? "font-medium text-ink" : "text-ink-2")}>
          <Linkified text={rule.code.startsWith("DEC-") ? humanize(rule.message) : rule.message} />
        </p>
        <RuleEvidence rule={rule} />
      </div>
    </li>
  );
}

export function StageList({
  order,
  stages,
  done,
  verdict = null,
}: {
  order: { code: string; name: string }[];
  stages: Record<string, Stage>;
  done: boolean;
  verdict?: Verdict | null;
}) {
  // Explicit open/closed choices by the user; anything not chosen follows the default below.
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const names = Object.fromEntries(order.map((o) => [o.code, o.name]));
  const index = Object.fromEntries(order.map((o, i) => [o.code, i + 1]));
  if (!order.length) return null;

  return (
    <div className="space-y-6">
      {PHASES.map((phase) => (
        <section key={phase.title} aria-label={phase.title}>
          <h3 className="mb-1 font-display text-lg italic text-ink-2">{phase.title}</h3>
          <ol>
            {phase.codes.map((code, i) => {
              const stage = stages[code];
              const status = stage?.status ?? "pending";
              const shown = markFor(code, status, verdict);
              const settled = status !== "pending" && status !== "running";
              const expandable = !!stage && (stage.rules.length > 0 || !!stage.skip_reason);
              // When the run is finished, problems and the money check (S7) start open.
              const defaultOpen = done && (shown === "flagged" || shown === "failed" || (code === "S7" && status !== "skipped"));
              const expanded = open[code] ?? defaultOpen;
              const last = i === phase.codes.length - 1;
              return (
                <li key={code} className="relative grid grid-cols-[2.25rem_minmax(0,1fr)] gap-x-4">
                  {/* the rail: solid once this stage has settled */}
                  {!last && (
                    <span
                      aria-hidden
                      className={cn("absolute left-[1.0625rem] top-10 bottom-0 w-0.5", settled ? "bg-approve/50" : "bg-rule")}
                    />
                  )}
                  <div className="pt-2">
                    <Marker code={code} status={shown} />
                  </div>
                  <div className={cn("min-w-0 pb-4", !last && "border-b border-rule/70")}>
                    <button
                      type="button"
                      disabled={!expandable}
                      aria-expanded={expandable ? expanded : undefined}
                      onClick={() => setOpen((o) => ({ ...o, [code]: !expanded }))}
                      className={cn("group flex w-full items-start gap-3 pt-3 text-left", expandable && "cursor-pointer")}
                    >
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span className="figures text-xs text-ink-3">{index[code]}</span>
                          <span className={cn("font-semibold", status === "pending" ? "text-ink-3" : "text-ink")}>{names[code]}</span>
                          {META[code]?.ai && (
                            <span className="rounded-[4px] border border-ink/25 px-1.5 py-px text-[0.68rem] font-semibold tracking-wide text-ink-2">
                              AI
                            </span>
                          )}
                        </span>
                        <span
                          className={cn(
                            "mt-0.5 block text-sm",
                            shown === "flagged" ? "text-hold" : shown === "failed" ? "text-reject" : "text-ink-2",
                          )}
                        >
                          <span className="sr-only">{STATUS_TEXT[status]}: </span>
                          {status === "running" ? (META[code]?.ai ? "The AI is reading the document…" : "Checking…") : status === "pending" ? "Waiting" : humanize(stage?.summary)}
                        </span>
                      </span>
                      <span className="figures shrink-0 pt-0.5 text-xs text-ink-3">{settled ? duration(stage?.duration_ms) : ""}</span>
                      {expandable && (
                        <ChevronDown aria-hidden className={cn("mt-0.5 size-4 shrink-0 text-ink-3 transition-transform group-hover:text-ink", expanded && "rotate-180")} />
                      )}
                    </button>
                    {expandable && expanded && (
                      <div className="mt-1">
                        {stage.skip_reason && <p className="py-1.5 text-sm text-ink-2">Not run: {sentence(stage.skip_reason)}</p>}
                        <ul>{stage.rules.map((rule, r) => <RuleLine key={`${rule.code}-${r}`} rule={rule} />)}</ul>
                      </div>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      ))}
    </div>
  );
}
