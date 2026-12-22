"""S8: Decide. Pure rules, no AI (D-002, D-005).

  * any REJECT rule            -> REJECT
  * else any HOLD rule         -> HOLD
  * else APPROVE, but ONLY IF every check stage (S3-S7) ran and produced positive evidence.
    "No problems found" is not enough: a stage that was skipped, or that passed nothing,
    blocks approval (fail closed). That guard is rule DEC-INCOMPLETE.
"""

from dataclasses import dataclass, field

from .results import RuleResult, StageReport

STAGE = "S8"
REQUIRED_STAGES = ("S3", "S4", "S5", "S6", "S7")


@dataclass
class Decision:
    verdict: str  # approve | hold | reject
    reasons: list[RuleResult] = field(default_factory=list)  # the rules that drove the verdict
    next_action: str | None = None
    report: StageReport | None = None


def decide(stages: list[StageReport], extra_rules: list[RuleResult] | None = None) -> Decision:
    all_rules = [r for s in stages for r in s.rules] + list(extra_rules or [])
    rejects = [r for r in all_rules if r.outcome == "reject"]
    holds = [r for r in all_rules if r.outcome == "hold"]

    by_stage = {s.stage: s for s in stages}
    gaps = []
    for code in REQUIRED_STAGES:
        stage = by_stage.get(code)
        if stage is None:
            gaps.append(f"{code} did not run")
        elif stage.skipped_reason:
            gaps.append(f"{code} skipped ({stage.skipped_reason})")
        elif not stage.has_positive_evidence:
            gaps.append(f"{code} produced no positive evidence")

    decision_rules: list[RuleResult] = []
    if rejects:
        verdict, reasons = "reject", rejects
    elif holds:
        verdict, reasons = "hold", holds
    elif gaps:
        guard = RuleResult("DEC-INCOMPLETE", STAGE, "hold",
                           "Not every check produced positive evidence, so the invoice cannot be approved: " + "; ".join(gaps) + ".",
                           {"gaps": gaps}, "AP clerk: review the run trail.")
        decision_rules.append(guard)
        verdict, reasons = "hold", [guard]
    else:
        verdict, reasons = "approve", []

    if verdict == "approve":
        passed = sum(1 for s in stages if s.stage in REQUIRED_STAGES for r in s.rules if r.outcome == "pass")
        decision_rules.append(RuleResult("DEC-APPROVE", STAGE, "pass",
                                         f"All {passed} checks passed with evidence across stages S3–S7.", {"checks_passed": passed}))
        next_action = "Release for payment on the due date."
        summary = "APPROVE: every check passed"
    else:
        decision_rules.append(RuleResult(
            f"DEC-{verdict.upper()}", STAGE, "info",
            f"{verdict.upper()} because of: " + ", ".join(dict.fromkeys(r.code for r in reasons)) + ".",
            {"triggered_by": [r.code for r in reasons]},
        ))
        next_action = next((r.action for r in reasons if r.action), "AP clerk: review the run trail.")
        summary = f"{verdict.upper()}: " + ", ".join(dict.fromkeys(r.code for r in reasons))

    report = StageReport(STAGE, "Decide", decision_rules, summary,
                         {"verdict": verdict, "triggered_by": [r.code for r in reasons]})
    return Decision(verdict, reasons, next_action, report)
