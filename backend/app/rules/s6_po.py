"""S6: Which PO does this invoice bill against?

Explicit reference -> lookup -> checks (exists, belongs to this vendor, open, same currency).
No PO number -> always HOLD ("No PO, no pay", D-014). Phase 6 (EC-D) adds ranked PO
suggestions for the reviewer.
"""

from ..policy import get_policy
from .context import MasterData, NormInvoice, PoRecord
from .parsing import normalise_doc_number
from .results import RuleResult, StageReport
from .s4_vendor import VendorMatch

STAGE = "S6"


def match_po(inv: NormInvoice, vendor: VendorMatch, master: MasterData) -> tuple[PoRecord | None, StageReport]:
    rules: list[RuleResult] = []

    if not inv.po_reference_norm:
        rules.append(RuleResult(
            "PO-MISSING", STAGE, "hold",
            "No PO number on the invoice. Policy is 'No PO, no pay': a person must confirm which PO this bills against.",
            {}, "Reviewer: confirm the correct PO, or ask the vendor to reissue with a PO number.",
        ))
        return None, StageReport(STAGE, "PO match", rules, "No PO reference on invoice", {"match_method": "none"})

    po = next((p for p in master.pos if normalise_doc_number(p.po_number) == inv.po_reference_norm), None)
    if po is None:
        rules.append(RuleResult(
            "PO-NOT-FOUND", STAGE, "hold", f"PO '{inv.po_reference_raw}' does not exist in the PO register.",
            {"po_reference": inv.po_reference_raw},
            "Buyer: confirm the PO number; the vendor may have quoted it incorrectly.",
        ))
        return None, StageReport(STAGE, "PO match", rules, f"{inv.po_reference_raw} not found", {"match_method": "none"})

    rules.append(RuleResult("PO-MATCH", STAGE, "pass", f"Invoice references {po.po_number} (explicit).",
                            {"po_number": po.po_number, "method": "explicit"}))

    if vendor.vendor is not None and po.vendor_id != vendor.vendor.id:
        owner = master.vendor(po.vendor_id)
        rules.append(RuleResult(
            "PO-VENDOR-MISMATCH", STAGE, "hold",
            f"{po.po_number} belongs to {owner.legal_name if owner else 'another vendor'}, not {vendor.vendor.legal_name}.",
            {"po_vendor": owner.code if owner else None, "invoice_vendor": vendor.vendor.code},
            "Buyer: confirm the PO; possible wrong reference or misdirected invoice.",
        ))
    if po.status != "open":
        rules.append(RuleResult(
            "PO-CLOSED", STAGE, "hold", f"{po.po_number} is {po.status.upper()}; no further invoices can be booked against it.",
            {"po_status": po.status}, f"Buyer ({po.buyer_name or 'owner'}): reopen the PO or confirm the invoice is not payable.",
        ))
    currency = inv.currency or po.currency
    expected = get_policy().tax.currency
    if currency != po.currency or currency != expected:
        rules.append(RuleResult(
            "CUR-MISMATCH", STAGE, "hold", f"Invoice currency {currency} does not match the PO currency {po.currency}.",
            {"invoice_currency": currency, "po_currency": po.currency},
            "AP clerk: ask the vendor to reissue in the PO currency.",
        ))
    elif inv.currency is None:
        rules.append(RuleResult("CUR-ASSUMED", STAGE, "info", f"Currency not printed; assumed {po.currency} (PO currency)."))

    blocking = [r for r in rules if r.blocking]
    summary = f"Matched {po.po_number} (explicit reference)" + (
        f"; {', '.join(r.code for r in blocking)}" if blocking else f"; open, {po.currency}")
    return po, StageReport(STAGE, "PO match", rules, summary,
                           {"po_number": po.po_number, "match_method": "explicit", "buyer": po.buyer_name})
