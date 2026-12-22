import { Check, Clock, X } from "lucide-react";
import { OUTCOME_LABEL, type FinalOutcome } from "@/lib/api";
import { cn } from "@/lib/utils";

const STYLE: Record<FinalOutcome, { icon: typeof Check; className: string }> = {
  approved: { icon: Check, className: "text-approve" },
  pending_review: { icon: Clock, className: "text-hold" },
  rejected: { icon: X, className: "text-reject" },
};

/** Outcome as icon + word, never colour alone. */
export function OutcomeTag({ outcome, className }: { outcome: FinalOutcome; className?: string }) {
  const { icon: Icon, className: tone } = STYLE[outcome];
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-medium", tone, className)}>
      <Icon aria-hidden className="size-4" strokeWidth={2.5} />
      {outcome === "pending_review" ? "Waiting for review" : OUTCOME_LABEL[outcome]}
    </span>
  );
}
