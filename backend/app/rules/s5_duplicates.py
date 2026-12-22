"""S5: Have we seen this invoice before? (D-009, EC-A)

Compared only against invoices that are Approved or still in review: a corrected resubmission
of a REJECTED invoice is legitimate, so a rejected match is only noted, never flagged.

Number-based (certain enough to act on):
  DUP-FILE / DUP-FILE-RETRY  identical file bytes (runs at S0)
  DUP-EXACT                  same vendor + same normalised number + same total, already APPROVED -> REJECT
  DUP-IN-QUEUE               ... same, but the earlier one is still awaiting review -> HOLD
  DUP-NUMBER-CONFLICT        same number, different total -> HOLD (corrected reissue or number reuse?)

Disguised (a judgment call, so HOLD with the earlier invoice side by side):
  DUP-SUSPECT                different number, but same vendor + same total + same PO + dates within the window
                             (non-recurring POs only)
  DUP-PERIOD                 recurring PO: same service period already billed (monthly rent, housekeeping...)
  DUP-PERIOD-MISSING         recurring PO but no service period printed: we can't tell which month is billed
"""

import re
from datetime import datetime

from ..formatting import rupees
from ..policy import get_policy
from .context import NormInvoice, PoRecord, PriorInvoice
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


def normalise_period(raw: str | None) -> str | None:
    """'December 2026' / 'Dec-2026' / '12/2026' / 'Dec 1-31, 2026' -> '2026-12'. Unknown formats: squashed text."""
    if not raw:
        return None
    text = raw.strip()
    for fmt in ("%B %Y", "%b %Y", "%b-%Y", "%B-%Y", "%m/%Y", "%m-%Y", "%Y-%m"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m")
        except ValueError:
            pass
    month = re.search(r"(?i)\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", text)
    year = re.search(r"\b(20\d{2})\b", text)
    if month and year:
        return datetime.strptime(f"{month.group(1).title()} {year.group(1)}", "%b %Y").strftime("%Y-%m")
    return re.sub(r"[^a-z0-9]", "", text.lower()) or None


def check_duplicates(inv: NormInvoice, vendor: VendorMatch, priors: list[PriorInvoice],
                     po: PoRecord | None = None) -> StageReport:
    if vendor.vendor is None:
        return StageReport(STAGE, "Duplicate check", skipped_reason="Vendor not identified, so invoice history cannot be matched.",
                           summary="Skipped: vendor not identified")
    if not inv.invoice_number_norm:
        return StageReport(STAGE, "Duplicate check", skipped_reason="No invoice number to compare.",
                           summary="Skipped: no invoice number")

    policy = get_policy().duplicates
    vendor_id = vendor.vendor.id
    history = [p for p in priors if p.vendor_id == vendor_id]
    rules: list[RuleResult] = []

    # ---- same invoice number ------------------------------------------------------------
    for prior in [p for p in history if p.invoice_number_norm == inv.invoice_number_norm and p.final_outcome in LIVE]:
        same_total = inv.total is not None and prior.total is not None and abs(inv.total - prior.total) <= policy.total_abs
        evidence = {"earlier_run": prior.display_id, "invoice_number": inv.invoice_number_raw,
                    "earlier_number": prior.invoice_number_raw, "normalised": inv.invoice_number_norm,
                    "earlier_total": prior.total, "this_total": inv.total}
        if same_total and prior.final_outcome == "approved":
            certain = vendor.method == "gstin"
            rules.append(RuleResult(
                "DUP-EXACT", STAGE, "reject" if certain else "hold",
                f"Exact duplicate: invoice '{inv.invoice_number_raw}' is the same as '{prior.invoice_number_raw or inv.invoice_number_norm}' "
                f"already APPROVED in {prior.display_id} (both normalise to '{inv.invoice_number_norm}'; same vendor, "
                f"same total {rupees(inv.total)}).",
                evidence,
                "Do not pay. Inform the vendor this invoice was already processed." if certain
                else "AP clerk: confirm the duplicate (vendor matched by name only).",
            ))
        elif same_total:
            rules.append(RuleResult("DUP-IN-QUEUE", STAGE, "hold",
                                    f"The same invoice is already awaiting review in {prior.display_id}.", evidence,
                                    f"Reviewer: resolve {prior.display_id} first; this copy is likely a resend."))
        else:
            rules.append(RuleResult(
                "DUP-NUMBER-CONFLICT", STAGE, "hold",
                f"Invoice number {inv.invoice_number_raw} was already used in {prior.display_id} with a different total "
                f"({_money(prior.total)} vs {_money(inv.total)}): corrected reissue or number reuse?",
                evidence, "AP clerk: ask the vendor whether this replaces the earlier invoice (a credit note may be needed).",
            ))

    # ---- disguised duplicates: different number ------------------------------------------
    others = [p for p in history if p.final_outcome in LIVE and p.invoice_number_norm != inv.invoice_number_norm]
    po_id = po.id if po else None
    if po is not None and po.is_recurring:
        period = normalise_period(inv.service_period)
        if period is None:
            rules.append(RuleResult(
                "DUP-PERIOD-MISSING", STAGE, "hold",
                f"{po.po_number} is a recurring PO, but the invoice does not state which period it bills, so a repeat "
                "billing of the same month cannot be ruled out.",
                {"po_number": po.po_number}, "AP clerk: ask the vendor to state the service period on the invoice.",
            ))
        else:
            for prior in [p for p in others if p.po_id == po_id and normalise_period(p.service_period) == period]:
                rules.append(RuleResult(
                    "DUP-PERIOD", STAGE, "hold",
                    f"Service period '{inv.service_period}' on recurring {po.po_number} was already billed in {prior.display_id} "
                    f"(invoice {prior.invoice_number_raw}, {_money(prior.total)}).",
                    {"earlier_run": prior.display_id, "earlier_number": prior.invoice_number_raw, "period": period,
                     "earlier_total": prior.total, "this_total": inv.total},
                    "AP clerk: confirm with the vendor; the same month appears to be billed twice.",
                ))
    elif inv.total is not None and inv.invoice_date is not None:
        for prior in others:
            if prior.po_id != po_id or prior.total is None or prior.invoice_date is None:
                continue
            days = abs((inv.invoice_date - prior.invoice_date).days)
            if abs(inv.total - prior.total) <= policy.total_abs and days <= policy.window_days:
                rules.append(RuleResult(
                    "DUP-SUSPECT", STAGE, "hold",
                    f"Suspected duplicate: same vendor, same PO{f' ({po.po_number})' if po else ''} and same total "
                    f"{rupees(inv.total)} as invoice '{prior.invoice_number_raw}' in {prior.display_id}, dated {days} day(s) apart, "
                    f"but under a different number ('{inv.invoice_number_raw}').",
                    {"earlier_run": prior.display_id, "earlier_number": prior.invoice_number_raw,
                     "earlier_date": prior.invoice_date, "earlier_total": prior.total,
                     "this_number": inv.invoice_number_raw, "this_date": inv.invoice_date, "this_total": inv.total,
                     "days_apart": days, "window_days": policy.window_days},
                    f"AP clerk: compare with {prior.display_id} side by side; confirm with the vendor whether this is a re-bill.",
                ))

    # ---- notes + positive evidence -------------------------------------------------------------
    for prior in [p for p in history if p.invoice_number_norm == inv.invoice_number_norm and p.final_outcome == "rejected"]:
        rules.append(RuleResult("DUP-PREVIOUSLY-REJECTED", STAGE, "info",
                                f"Same number was previously rejected in {prior.display_id}; treating this as a resubmission.",
                                {"earlier_run": prior.display_id}))
    if not any(r.blocking for r in rules):
        basis = "service period" if po is not None and po.is_recurring else f"total/PO within {policy.window_days} days"
        rules.append(RuleResult("DUP-CHECK", STAGE, "pass",
                                f"No duplicate among {len(history)} earlier invoice(s) from this vendor "
                                f"(checked: number '{inv.invoice_number_norm}', file, {basis}).",
                                {"compared_against": len(history)}))

    blocking = [r for r in rules if r.blocking]
    summary = "No duplicate found" if not blocking else "; ".join(dict.fromkeys(r.code for r in blocking))
    return StageReport(STAGE, "Duplicate check", rules, summary)


def _money(value) -> str:
    return rupees(value) if value is not None else "-"
