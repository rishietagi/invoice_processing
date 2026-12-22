"""S5: Have we seen this invoice before? (D-009)

Compared only against invoices that are Approved or still in review: a corrected resubmission
of a REJECTED invoice is legitimate, so a rejected match is only noted, never flagged.

Built in Phase 5 (number-based): DUP-FILE, DUP-EXACT, DUP-IN-QUEUE, DUP-NUMBER-CONFLICT.
Phase 6 (EC-A) adds the "disguised" heuristics: DUP-SUSPECT and DUP-PERIOD.
"""

from ..formatting import rupees
from ..policy import get_policy
from .context import NormInvoice, PriorInvoice
from .results import RuleResult, StageReport
from .s4_vendor import VendorMatch

STAGE = "S5"
LIVE = ("approved", "pending_review")


def check_file_duplicate(file_hash: str, priors: list[PriorInvoice]) -> RuleResult | None:
    """Runs at S0: the exact same file bytes were uploaded before."""
    same = [p for p in priors if p.file_hash == file_hash]
    approved = next((p for p in same if p.final_outcome == "approved"), None)
    if approved:
        return RuleResult("DUP-FILE", "S0", "reject",
                          f"This exact file was already processed and APPROVED in {approved.display_id}.",
                          {"original_run": approved.display_id},
                          "Do not pay. This file has already been approved for payment.")
    if same:
        return RuleResult("DUP-FILE-RETRY", "S0", "info",
                          f"Same file as {same[-1].display_id} (outcome: {same[-1].final_outcome or 'incomplete'}); re-processing.",
                          {"earlier_run": same[-1].display_id})
    return None


def check_duplicates(inv: NormInvoice, vendor: VendorMatch, priors: list[PriorInvoice]) -> StageReport:
    if vendor.vendor is None:
        return StageReport(STAGE, "Duplicate check", skipped_reason="Vendor not identified, so invoice history cannot be matched.",
                           summary="Skipped: vendor not identified")
    if not inv.invoice_number_norm:
        return StageReport(STAGE, "Duplicate check", skipped_reason="No invoice number to compare.",
                           summary="Skipped: no invoice number")

    tol = get_policy().duplicates.total_abs
    same_number = [p for p in priors if p.vendor_id == vendor.vendor.id and p.invoice_number_norm == inv.invoice_number_norm]
    live = [p for p in same_number if p.final_outcome in LIVE]
    rules: list[RuleResult] = []

    for prior in live:
        same_total = inv.total is not None and prior.total is not None and abs(inv.total - prior.total) <= tol
        evidence = {"earlier_run": prior.display_id, "invoice_number": inv.invoice_number_raw,
                    "normalised": inv.invoice_number_norm, "earlier_total": prior.total, "this_total": inv.total}
        if same_total and prior.final_outcome == "approved":
            certain = vendor.method == "gstin"
            rules.append(RuleResult(
                "DUP-EXACT", STAGE, "reject" if certain else "hold",
                f"Exact duplicate of invoice {inv.invoice_number_raw} already APPROVED in {prior.display_id} "
                f"(same vendor, same number '{inv.invoice_number_norm}' after normalising, same total {rupees(inv.total)}).",
                evidence,
                "Do not pay. Inform the vendor this invoice was already processed." if certain
                else "AP clerk: confirm the duplicate (vendor matched by name only).",
            ))
        elif same_total:
            rules.append(RuleResult(
                "DUP-IN-QUEUE", STAGE, "hold",
                f"The same invoice is already awaiting review in {prior.display_id}.", evidence,
                f"Reviewer: resolve {prior.display_id} first; this copy is likely a resend.",
            ))
        else:
            rules.append(RuleResult(
                "DUP-NUMBER-CONFLICT", STAGE, "hold",
                f"Invoice number {inv.invoice_number_raw} was already used in {prior.display_id} with a different total "
                f"({rupees(prior.total) if prior.total is not None else '-'} vs {rupees(inv.total) if inv.total is not None else '-'}): "
                "corrected reissue or number reuse?",
                evidence, "AP clerk: ask the vendor whether this replaces the earlier invoice (a credit note may be needed).",
            ))

    rejected = [p for p in same_number if p.final_outcome == "rejected"]
    for prior in rejected:
        rules.append(RuleResult("DUP-PREVIOUSLY-REJECTED", STAGE, "info",
                                f"Same number was previously rejected in {prior.display_id}; treating this as a resubmission.",
                                {"earlier_run": prior.display_id}))

    if not any(r.blocking for r in rules):
        rules.append(RuleResult("DUP-CHECK", STAGE, "pass",
                                f"No approved or pending invoice from this vendor with number '{inv.invoice_number_norm}'.",
                                {"compared_against": len([p for p in priors if p.vendor_id == vendor.vendor.id])}))

    blocking = [r for r in rules if r.blocking]
    summary = "No duplicate found" if not blocking else "; ".join(r.code for r in blocking)
    return StageReport(STAGE, "Duplicate check", rules, summary)
