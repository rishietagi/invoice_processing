"""S7: Do the lines, prices, quantities and tax fit the PO and what is still open on it?

Line matching is a deterministic cascade (D-011): item code -> description similarity
(single best candidate above the policy threshold) -> unmatched = HOLD. Every match records
how it was made. The AI never maps lines, because the mapping drives the verdict.

Price tolerance (D-010): overcharge = (invoice rate - PO rate) x invoiced qty;
hold if overcharge > min(price_pct % of the invoiced value at PO price, price_abs).
Under-billing up to under_billing_info_pct is info; beyond it, hold.
PO balance (D-012): invoiced qty (or value for service lines) must fit the OPEN amount.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from rapidfuzz import fuzz, utils

from ..formatting import qty, rupees
from ..policy import get_policy
from .context import NormInvoice, NormLine, PoLineRecord, PoRecord
from .parsing import normalise_doc_number
from .results import RuleResult, StageReport
from .s4_vendor import VendorMatch

STAGE = "S7"
TWO = Decimal("0.01")
HUNDRED = Decimal("100")


@dataclass
class LineMatch:
    line: NormLine
    po_line: PoLineRecord | None
    method: str  # item_code | description | none
    score: int | None = None


def match_lines(inv: NormInvoice, po: PoRecord) -> list[LineMatch]:
    threshold = get_policy().extraction.description_match_min
    matches = []
    for line in inv.lines:
        code = normalise_doc_number(line.item_code)
        by_code = [pl for pl in po.lines if pl.item_code and normalise_doc_number(pl.item_code) == code] if code else []
        if len(by_code) == 1:
            matches.append(LineMatch(line, by_code[0], "item_code"))
            continue
        scored = sorted(
            ((int(fuzz.token_set_ratio(line.description or "", pl.description, processor=utils.default_process)), pl)
             for pl in po.lines),
            key=lambda pair: pair[0], reverse=True,
        )
        if scored and scored[0][0] >= threshold and (len(scored) == 1 or scored[0][0] > scored[1][0]):
            matches.append(LineMatch(line, scored[0][1], "description", scored[0][0]))
        else:
            matches.append(LineMatch(line, None, "none", scored[0][0] if scored else None))
    return matches


def reconcile(inv: NormInvoice, po: PoRecord | None, vendor: VendorMatch) -> StageReport:
    if po is None:
        return StageReport(STAGE, "Reconcile vs PO", skipped_reason="No PO matched, so there is nothing to reconcile against.",
                           summary="Skipped: no PO")
    if not inv.lines:
        return StageReport(STAGE, "Reconcile vs PO", skipped_reason="No line items extracted.", summary="Skipped: no lines")

    policy = get_policy()
    rules: list[RuleResult] = []
    matches = match_lines(inv, po)

    # ---- line matching -------------------------------------------------------------
    unmatched = [m for m in matches if m.po_line is None]
    for m in unmatched:
        rules.append(RuleResult(
            "LINE-UNMATCHED", STAGE, "hold",
            f"Invoice line {m.line.index} '{m.line.description}' matches no line on {po.po_number}"
            + (f" (best description similarity {m.score}%, needs {policy.extraction.description_match_min}%)." if m.score is not None else "."),
            {"line": m.line.index, "description": m.line.description, "best_score": m.score},
            f"Buyer ({po.buyer_name or 'owner'}): confirm whether this item was ordered.",
        ))
    if not unmatched:
        methods = ", ".join(f"L{m.line.index}→PO L{m.po_line.line_no} ({'item code' if m.method == 'item_code' else f'description {m.score}%'})"
                            for m in matches)
        rules.append(RuleResult("LINE-MATCH", STAGE, "pass", f"All {len(matches)} lines matched: {methods}.",
                                {"matches": [{"line": m.line.index, "po_line": m.po_line.line_no, "method": m.method,
                                              "score": m.score} for m in matches]}))

    # ---- price tolerance per matched line ---------------------------------------------
    for m in matches:
        pl = m.po_line
        if pl is None or pl.billing_basis != "quantity":
            continue
        if m.line.unit_price is None or m.line.quantity is None:
            rules.append(RuleResult("TOL-PRICE", STAGE, "hold", f"Line {m.line.index}: rate or quantity missing; cannot check price.",
                                    {"line": m.line.index}, "AP clerk: check the line on the PDF."))
            continue
        rules.append(_price_rule(m.line, pl, po))

    # ---- PO balance (ledger) per PO line --------------------------------------------
    billed_qty: dict[int, Decimal] = defaultdict(Decimal)
    billed_value: dict[int, Decimal] = defaultdict(Decimal)
    for m in matches:
        if m.po_line is None:
            continue
        billed_qty[m.po_line.id] += m.line.quantity or Decimal("0")
        billed_value[m.po_line.id] += m.line.amount or Decimal("0")
    for pl in po.lines:
        if pl.id not in billed_qty:
            continue
        rules.append(_ledger_rule(pl, po, billed_qty[pl.id], billed_value[pl.id]))

    # ---- GST type and rate ------------------------------------------------------------
    rules += _tax_rules(inv, po, matches)

    blocking = [r for r in rules if r.blocking]
    summary = (f"{len(matches)} line{"s" if len(matches) != 1 else ""} reconciled against {po.po_number}: prices, quantities and GST within policy"
               if not blocking else f"{len(blocking)} reconciliation issue(s): " + ", ".join(sorted({r.code for r in blocking})))
    output = {"lines": [{
        "line": m.line.index, "description": m.line.description,
        "po_line": m.po_line.line_no if m.po_line else None, "method": m.method, "score": m.score,
        "invoice_qty": m.line.quantity, "invoice_rate": m.line.unit_price,
        "po_rate": m.po_line.unit_price if m.po_line else None,
        "open_qty_before": m.po_line.open_qty if m.po_line else None,
    } for m in matches]}
    return StageReport(STAGE, "Reconcile vs PO", rules, summary, output)


def _price_rule(line: NormLine, pl: PoLineRecord, po: PoRecord) -> RuleResult:
    tol = get_policy().tolerance
    invoiced_at_po_price = (line.quantity * pl.unit_price).quantize(TWO, ROUND_HALF_UP)
    diff_per_unit = line.unit_price - pl.unit_price
    impact = (diff_per_unit * line.quantity).quantize(TWO, ROUND_HALF_UP)
    variance_pct = (diff_per_unit / pl.unit_price * HUNDRED).quantize(TWO, ROUND_HALF_UP) if pl.unit_price else Decimal("0")
    pct_limit = (invoiced_at_po_price * tol.price_pct / HUNDRED).quantize(TWO, ROUND_HALF_UP)
    limit = min(pct_limit, tol.price_abs)
    evidence = {
        "line": line.index, "po_line": pl.line_no, "invoice_rate": line.unit_price, "po_rate": pl.unit_price,
        "quantity": line.quantity, "variance_pct": variance_pct, "impact": impact,
        "limit": limit, "limit_rule": f"min({tol.price_pct}% of {rupees(invoiced_at_po_price)}, {rupees(tol.price_abs)})",
    }
    label = f"Line {line.index} ({line.description})"

    if impact > 0:
        if impact > limit:
            return RuleResult(
                "TOL-PRICE", STAGE, "hold",
                f"{label}: billed {rupees(line.unit_price)} vs PO {rupees(pl.unit_price)} (+{variance_pct}%). "
                f"Overcharge {rupees(impact)} exceeds the limit of {rupees(limit)}.",
                evidence, f"Buyer ({po.buyer_name or 'owner'}): approve the price change, or request a credit note.",
            )
        return RuleResult(
            "TOL-PRICE", STAGE, "pass",
            f"{label}: billed {rupees(line.unit_price)} vs PO {rupees(pl.unit_price)} (+{variance_pct}%). "
            f"Overcharge {rupees(impact)} is within tolerance (limit {rupees(limit)}).",
            evidence,
        )
    if impact < 0:
        under_pct = -variance_pct
        if under_pct > tol.under_billing_info_pct:
            return RuleResult(
                "TOL-UNDER", STAGE, "hold",
                f"{label}: billed {rupees(line.unit_price)} vs PO {rupees(pl.unit_price)} ({variance_pct}%): "
                f"unexpectedly low (more than {tol.under_billing_info_pct}% under). Wrong item or misread?",
                evidence, "AP clerk: confirm the item and rate with the PDF and the buyer.",
            )
        return RuleResult("TOL-UNDER", STAGE, "info",
                          f"{label}: billed {rupees(-impact)} under the PO price ({variance_pct}%), within the {tol.under_billing_info_pct}% band.",
                          evidence)
    return RuleResult("TOL-PRICE", STAGE, "pass", f"{label}: rate {rupees(line.unit_price)} matches the PO exactly.", evidence)


def _ledger_rule(pl: PoLineRecord, po: PoRecord, billed_qty: Decimal, billed_value: Decimal) -> RuleResult:
    tol = get_policy().tolerance.arithmetic_abs
    label = f"{po.po_number} line {pl.line_no}"
    if pl.billing_basis == "value":
        evidence = {"po_line": pl.line_no, "basis": "value", "ordered_value": pl.line_value,
                    "open_value": pl.open_value, "this_invoice": billed_value}
        if billed_value > pl.open_value + tol:
            return RuleResult(
                "LEDGER-OVERRUN", STAGE, "hold",
                f"{label}: {rupees(pl.line_value)} ordered, {rupees(pl.line_value - pl.open_value)} already billed "
                f"({rupees(pl.open_value)} still open), this invoice bills {rupees(billed_value)} → "
                f"{rupees(billed_value - pl.open_value)} over the PO.",
                evidence, f"Buyer ({po.buyer_name or 'owner'}): raise a PO amendment or reject the excess.",
            )
        return RuleResult("LEDGER-BALANCE", STAGE, "pass",
                          f"{label}: bills {rupees(billed_value)} of {rupees(pl.open_value)} still open.", evidence)

    evidence = {"po_line": pl.line_no, "basis": "quantity", "ordered_qty": pl.quantity,
                "already_billed": pl.quantity - pl.open_qty, "open_qty": pl.open_qty, "this_invoice": billed_qty}
    if billed_qty > pl.open_qty:
        return RuleResult(
            "LEDGER-OVERRUN", STAGE, "hold",
            f"{label}: {qty(pl.quantity)} ordered, {qty(pl.quantity - pl.open_qty)} already billed ({qty(pl.open_qty)} still open), "
            f"this invoice bills {qty(billed_qty)} → {qty(billed_qty - pl.open_qty)} {pl.uom} over the PO.",
            evidence, f"Buyer ({po.buyer_name or 'owner'}): confirm the extra quantity (PO amendment) or reject the excess.",
        )
    return RuleResult("LEDGER-BALANCE", STAGE, "pass",
                      f"{label}: bills {qty(billed_qty)} of {qty(pl.open_qty)} {pl.uom} still open.", evidence)


def _tax_rules(inv: NormInvoice, po: PoRecord, matches: list[LineMatch]) -> list[RuleResult]:
    policy = get_policy()
    tol = policy.tolerance.arithmetic_abs
    rules: list[RuleResult] = []

    # Intra-state supply -> CGST + SGST; inter-state -> IGST (place of supply = our state).
    if inv.vendor_gstin:
        intra = inv.vendor_gstin[:2] == policy.company.state_code
        has_split = bool((inv.cgst or 0) > 0 or (inv.sgst or 0) > 0)
        has_igst = bool((inv.igst or 0) > 0)
        if intra and has_igst:
            rules.append(RuleResult("TAX-TYPE", STAGE, "hold",
                                    "Vendor and buyer are in the same state, so CGST + SGST applies, but the invoice charges IGST.",
                                    {"vendor_state": inv.vendor_gstin[:2], "buyer_state": policy.company.state_code},
                                    "AP clerk: ask the vendor to reissue with the correct GST type."))
        elif not intra and has_split:
            rules.append(RuleResult("TAX-TYPE", STAGE, "hold",
                                    "Inter-state supply, so IGST applies, but the invoice charges CGST + SGST.",
                                    {"vendor_state": inv.vendor_gstin[:2], "buyer_state": policy.company.state_code},
                                    "AP clerk: ask the vendor to reissue with the correct GST type."))
        elif has_split or has_igst:
            rules.append(RuleResult("TAX-TYPE", STAGE, "pass",
                                    f"GST type correct ({'CGST + SGST, intra-state' if intra else 'IGST, inter-state'})."))

    # Printed line rates must match the PO line rate. On a CGST + SGST (intra-state) invoice a line may
    # legitimately show the HALF rate (9% CGST + 9% SGST = 18%), so half the PO rate is also correct.
    split_tax = bool((inv.cgst or 0) > 0 or (inv.sgst or 0) > 0)
    for m in matches:
        if m.po_line is None or m.line.gst_rate is None:
            continue
        accepted = {m.po_line.gst_rate} | ({m.po_line.gst_rate / 2} if split_tax else set())
        if m.line.gst_rate not in accepted:
            rules.append(RuleResult("TAX-RATE", STAGE, "hold",
                                    f"Line {m.line.index}: GST {m.line.gst_rate}% printed, PO line rate is {m.po_line.gst_rate}%.",
                                    {"line": m.line.index, "invoice_rate": m.line.gst_rate, "po_rate": m.po_line.gst_rate},
                                    "AP clerk: confirm the correct GST rate with the vendor."))

    # Total GST must equal the sum of (line amount x PO GST rate).
    matched = [m for m in matches if m.po_line is not None and m.line.amount is not None]
    if inv.tax_total is not None and matched and len(matched) == len(matches) and not inv.amounts_include_tax:
        expected = sum(((m.line.amount * m.po_line.gst_rate / HUNDRED) for m in matched), Decimal("0")).quantize(TWO, ROUND_HALF_UP)
        rates = sorted({m.po_line.gst_rate for m in matched})
        allowed = tol * (len(matched) + 1)  # per-line rounding
        invalid = [r for r in rates if r not in policy.tax.valid_gst_rates]
        evidence = {"expected_gst": expected, "invoice_gst": inv.tax_total, "po_rates": rates, "tolerance": allowed}
        if invalid:
            rules.append(RuleResult("TAX-RATE", STAGE, "hold", f"PO GST rate(s) {invalid}% are not valid GST slabs.",
                                    evidence, "Procurement: correct the PO tax rate."))
        elif abs(expected - inv.tax_total) > allowed:
            rules.append(RuleResult("TAX-RATE", STAGE, "hold",
                                    f"GST charged {rupees(inv.tax_total)} but the PO rates ({', '.join(f'{r}%' for r in rates)}) "
                                    f"give {rupees(expected)}.", evidence, "AP clerk: confirm the GST rate with the vendor."))
        else:
            rules.append(RuleResult("TAX-RATE", STAGE, "pass",
                                    f"GST {rupees(inv.tax_total)} matches the PO rate(s) ({', '.join(f'{r}%' for r in rates)}).",
                                    evidence))
    return rules
