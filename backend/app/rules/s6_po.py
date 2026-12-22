"""S6: Which PO does this invoice bill against?

Explicit reference -> lookup -> checks (exists, belongs to this vendor, open, same currency).

No PO number -> always HOLD ("No PO, no pay", D-014, EC-D). The system never pays against a PO
the vendor did not cite, but it does the legwork: it ranks the vendor's OPEN POs by how well they
fit (lines matched, rates within tolerance, quantities within the open balance) and puts the
best candidates, with their evidence, in front of the reviewer to confirm.
"""

from decimal import ROUND_HALF_UP, Decimal

from ..policy import get_policy
from .context import MasterData, NormInvoice, PoRecord
from .parsing import normalise_doc_number
from .results import RuleResult, StageReport
from .s4_vendor import VendorMatch
from .s7_reconcile import match_lines

STAGE = "S6"
TWO = Decimal("0.01")


def lookup_po(reference_norm: str | None, master: MasterData) -> PoRecord | None:
    """Pure lookup by normalised PO number ('po 4471' == 'PO-4471'). Shared with S5."""
    if not reference_norm:
        return None
    return next((p for p in master.pos if normalise_doc_number(p.po_number) == reference_norm), None)


def suggest_pos(inv: NormInvoice, vendor: VendorMatch, master: MasterData) -> tuple[list[dict], list[str]]:
    """Rank this vendor's open POs for an invoice without a PO number. Returns (candidates, excluded)."""
    if vendor.vendor is None or not inv.lines:
        return [], []
    tol = get_policy().tolerance
    candidates, excluded = [], []
    for po in [p for p in master.pos if p.vendor_id == vendor.vendor.id]:
        if po.status != "open":
            excluded.append(f"{po.po_number} ({po.status})")
            continue
        matches = match_lines(inv, po)
        matched = [m for m in matches if m.po_line is not None]
        if not matched:
            continue
        rates_ok = qty_ok = 0
        line_evidence = []
        for m in matched:
            pl, line = m.po_line, m.line
            rate_fits = qty_fits = False
            if pl.billing_basis == "value":
                rate_fits = True
                qty_fits = line.amount is not None and line.amount <= pl.open_value
            elif line.unit_price is not None and line.quantity is not None:
                overcharge = ((line.unit_price - pl.unit_price) * line.quantity).quantize(TWO, ROUND_HALF_UP)
                limit = min((line.quantity * pl.unit_price * tol.price_pct / 100).quantize(TWO, ROUND_HALF_UP), tol.price_abs)
                rate_fits = overcharge <= limit and line.unit_price >= pl.unit_price * (1 - tol.under_billing_info_pct / 100)
                qty_fits = line.quantity <= pl.open_qty
            rates_ok += rate_fits
            qty_ok += qty_fits
            how = "item code" if m.method == "item_code" else f"description {m.score}%"
            line_evidence.append(f"invoice line {line.index} → PO line {pl.line_no} ({how})")
        coverage = len(matched) / len(inv.lines)
        score = round(60 * coverage + 25 * rates_ok / len(matched) + 15 * qty_ok / len(matched))
        strong = coverage == 1 and rates_ok == len(matched) and qty_ok == len(matched)
        candidates.append({
            "po_number": po.po_number, "score": score, "strong": strong,
            "lines_matched": f"{len(matched)}/{len(inv.lines)}",
            "rates_within_tolerance": f"{rates_ok}/{len(matched)}",
            "quantities_within_open_balance": f"{qty_ok}/{len(matched)}",
            "lines": line_evidence, "buyer": po.buyer_name,
        })
    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates[:3], excluded


def _describe(c: dict) -> str:
    strength = "strong match" if c["strong"] else "partial match"
    return (f"{c['po_number']} ({strength}: {c['lines_matched']} lines match, rates within tolerance "
            f"{c['rates_within_tolerance']}, quantities within open balance {c['quantities_within_open_balance']})")


def match_po(inv: NormInvoice, vendor: VendorMatch, master: MasterData) -> tuple[PoRecord | None, StageReport]:
    rules: list[RuleResult] = []

    if not inv.po_reference_norm:
        suggestions, excluded = suggest_pos(inv, vendor, master)
        if suggestions:
            best = suggestions[0]
            message = ("No PO number on the invoice. Policy is 'No PO, no pay', so a person must confirm the PO. "
                       f"Suggested: {_describe(best)}.")
            if len(suggestions) > 1:
                message += " Other candidates: " + "; ".join(_describe(c) for c in suggestions[1:]) + "."
            action = f"Reviewer: confirm {best['po_number']} (or choose another), then the invoice is re-checked against it."
            summary = f"No PO on invoice → suggested {best['po_number']} ({best['lines_matched']} lines match)"
        else:
            message = ("No PO number on the invoice, and no open PO from this vendor matches its lines. "
                       "Policy is 'No PO, no pay'.")
            action = "Buyer: identify the PO, or ask the vendor to reissue the invoice with a PO number."
            summary = "No PO on invoice; no matching open PO found"
        rules.append(RuleResult("PO-MISSING", STAGE, "hold", message,
                                {"suggestions": suggestions, "excluded": excluded}, action))
        return None, StageReport(STAGE, "PO match", rules, summary,
                                 {"match_method": "none", "suggestions": suggestions, "excluded": excluded})

    po = lookup_po(inv.po_reference_norm, master)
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
