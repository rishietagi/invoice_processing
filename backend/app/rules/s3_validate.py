"""S3: Validate the extraction. "The AI may read, but nothing it reads is trusted until
code has verified it" (D-019).

Checks: document type, mandatory fields, formats (GSTIN check digit, IFSC, dates, amounts),
date sanity, arithmetic, bill-to entity, grounding against the PDF text layer, and the
model's own low-confidence flags (weakest signal).
Any problem here caps the verdict at HOLD: a misread is never Rejected, only held.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..extraction.schema import InvoiceExtraction
from ..formatting import rupees
from ..policy import get_policy
from ..validators import is_valid_gstin, is_valid_ifsc, normalise_account_number, normalise_gstin, normalise_ifsc
from .context import NormInvoice, NormLine
from .parsing import (
    normalise_currency,
    normalise_doc_number,
    numbers_in_text,
    parse_amount,
    parse_date,
    squash,
)
from .results import RuleResult, StageReport

STAGE = "S3"
TWO = Decimal("0.01")
AMOUNT_FIELDS = ("subtotal", "cgst_amount", "sgst_amount", "igst_amount", "tax_total", "total")
CRITICAL_FIELDS = {
    "vendor_name", "vendor_gstin", "invoice_number", "invoice_date", "po_reference",
    "subtotal", "tax_total", "total", "bank_account_number", "bank_ifsc", "line_items",
}
ACTION_CHECK_PDF = "AP clerk: compare the flagged values with the PDF and correct or return the invoice."


def normalise(ex: InvoiceExtraction) -> NormInvoice:
    lines = [
        NormLine(
            index=i,
            description=ln.description,
            item_code=ln.item_code,
            quantity=parse_amount(ln.quantity),
            uom=ln.uom,
            unit_price=parse_amount(ln.unit_price),
            amount=parse_amount(ln.amount),
            gst_rate=parse_amount((ln.gst_rate or "").replace("%", "")) if ln.gst_rate else None,
        )
        for i, ln in enumerate(ex.line_items, start=1)
    ]
    return NormInvoice(
        document_type=ex.document_type,
        vendor_name=ex.vendor_name,
        vendor_gstin=normalise_gstin(ex.vendor_gstin) if ex.vendor_gstin else None,
        buyer_gstin=normalise_gstin(ex.buyer_gstin) if ex.buyer_gstin else None,
        invoice_number_raw=ex.invoice_number,
        invoice_number_norm=normalise_doc_number(ex.invoice_number),
        invoice_date=parse_date(ex.invoice_date),
        due_date=parse_date(ex.due_date),
        po_reference_raw=ex.po_reference,
        po_reference_norm=normalise_doc_number(ex.po_reference),
        currency=normalise_currency(ex.currency),
        amounts_include_tax=ex.amounts_include_tax,
        subtotal=parse_amount(ex.subtotal),
        cgst=parse_amount(ex.cgst_amount),
        sgst=parse_amount(ex.sgst_amount),
        igst=parse_amount(ex.igst_amount),
        tax_total=parse_amount(ex.tax_total),
        total=parse_amount(ex.total),
        bank_account=normalise_account_number(ex.bank_account_number) if ex.bank_account_number else None,
        bank_ifsc=normalise_ifsc(ex.bank_ifsc) if ex.bank_ifsc else None,
        service_period=ex.service_period,
        lines=lines,
    )


def validate(ex: InvoiceExtraction, pdf_text: str, is_scanned: bool, today: date) -> tuple[NormInvoice, StageReport]:
    inv = normalise(ex)
    rules = [
        _document_type(ex),
        _mandatory_fields(ex, inv),
        _formats(ex, inv),
        _date_range(inv, today),
        _arithmetic(inv),
        _bill_to(inv),
        _grounding(ex, inv, pdf_text, is_scanned),
        _model_confidence(ex),
    ]
    rules = [r for r in rules if r is not None]
    blocking = [r for r in rules if r.blocking]
    summary = (
        f"Extraction verified: {len(rules)} checks, no issues"
        if not blocking
        else f"{len(blocking)} extraction issue(s): " + "; ".join(r.code for r in blocking)
    )
    output = {"normalised": {
        "invoice_number": inv.invoice_number_raw, "invoice_number_norm": inv.invoice_number_norm,
        "invoice_date": inv.invoice_date, "po_reference": inv.po_reference_raw,
        "subtotal": inv.subtotal, "tax_total": inv.tax_total, "total": inv.total,
        "line_count": len(inv.lines), "is_scanned": is_scanned,
    }}
    return inv, StageReport(STAGE, "Validate extraction", rules, summary, output)


def _document_type(ex: InvoiceExtraction) -> RuleResult:
    if ex.document_type == "invoice":
        return RuleResult("EXT-DOC-TYPE", STAGE, "pass", "Document is a tax invoice.")
    label = "a credit/debit note" if ex.document_type == "credit_note" else "not an invoice"
    return RuleResult(
        "EXT-NOT-INVOICE", STAGE, "hold", f"Document appears to be {label}.",
        {"document_type": ex.document_type},
        "AP clerk: confirm the document type; credit notes follow a separate process.",
    )


def _mandatory_fields(ex: InvoiceExtraction, inv: NormInvoice) -> RuleResult:
    missing = []
    if not (ex.vendor_name or ex.vendor_gstin):
        missing.append("vendor name/GSTIN")
    if not ex.invoice_number:
        missing.append("invoice number")
    if not ex.invoice_date:
        missing.append("invoice date")
    if not ex.total:
        missing.append("total")
    if not ex.line_items:
        missing.append("line items")
    if missing:
        return RuleResult(
            "EXT-MISSING-FIELD", STAGE, "hold",
            "Not found on the document: " + ", ".join(missing) + ".",
            {"missing": missing},
            "AP clerk: request a complete invoice from the vendor.",
        )
    return RuleResult("EXT-MANDATORY", STAGE, "pass", "All mandatory fields present (vendor, number, date, total, lines).")


def _formats(ex: InvoiceExtraction, inv: NormInvoice) -> RuleResult:
    problems = []
    if inv.vendor_gstin and not is_valid_gstin(inv.vendor_gstin):
        problems.append(f"vendor GSTIN {inv.vendor_gstin} fails its check digit (misread or invalid)")
    if ex.invoice_date and inv.invoice_date is None:
        problems.append(f"invoice date '{ex.invoice_date}' is not a valid date")
    if ex.due_date and inv.due_date is None:
        problems.append(f"due date '{ex.due_date}' is not a valid date")
    if inv.bank_ifsc and not is_valid_ifsc(inv.bank_ifsc):
        problems.append(f"IFSC {inv.bank_ifsc} is not a valid format")
    for name in AMOUNT_FIELDS:
        raw = getattr(ex, name)
        if raw is not None and parse_amount(raw) is None:
            problems.append(f"{name.replace('_', ' ')} '{raw}' is not a number")
    for line in ex.line_items:
        for name in ("quantity", "unit_price", "amount"):
            raw = getattr(line, name)
            if raw is not None and parse_amount(raw) is None:
                problems.append(f"line value '{raw}' ({name}) is not a number")
    if problems:
        return RuleResult("EXT-FORMAT", STAGE, "hold", "Format problems: " + "; ".join(problems) + ".",
                          {"problems": problems}, ACTION_CHECK_PDF)
    detail = "GSTIN check digit valid, " if inv.vendor_gstin else ""
    return RuleResult("EXT-FORMAT", STAGE, "pass", f"Formats valid ({detail}dates and amounts parse).")


def _date_range(inv: NormInvoice, today: date) -> RuleResult | None:
    if inv.invoice_date is None:
        return None
    if inv.invoice_date > today:
        return RuleResult("EXT-DATE-RANGE", STAGE, "hold",
                          f"Invoice is dated in the future ({inv.invoice_date:%d %b %Y}).",
                          {"invoice_date": inv.invoice_date, "today": today},
                          "AP clerk: confirm the invoice date with the vendor.")
    if inv.invoice_date < today - timedelta(days=365):
        return RuleResult("EXT-DATE-RANGE", STAGE, "hold",
                          f"Invoice is more than a year old ({inv.invoice_date:%d %b %Y}).",
                          {"invoice_date": inv.invoice_date, "today": today},
                          "AP clerk: check whether this was already paid or is a resubmission.")
    return RuleResult("EXT-DATE-RANGE", STAGE, "pass", f"Invoice date {inv.invoice_date:%d %b %Y} is plausible.")


def _arithmetic(inv: NormInvoice) -> RuleResult | None:
    tol = get_policy().tolerance.arithmetic_abs
    issues: list[str] = []
    checks = 0

    for line in inv.lines:
        if line.quantity is not None and line.unit_price is not None and line.amount is not None:
            checks += 1
            expected = (line.quantity * line.unit_price).quantize(TWO, ROUND_HALF_UP)
            if abs(expected - line.amount) > tol:
                issues.append(f"line {line.index}: {line.quantity} × {line.unit_price} = {rupees(expected)}, "
                              f"but the invoice says {rupees(line.amount)}")

    amounts = [ln.amount for ln in inv.lines]
    if amounts and all(a is not None for a in amounts):
        line_sum = sum(amounts, Decimal("0"))
        target_name, target = ("total", inv.total) if inv.amounts_include_tax else ("subtotal", inv.subtotal)
        if target is not None:
            checks += 1
            if abs(line_sum - target) > tol:
                issues.append(f"line items add up to {rupees(line_sum)}, but the {target_name} is {rupees(target)}")

    components = [c for c in (inv.cgst, inv.sgst, inv.igst) if c is not None]
    tax = inv.tax_total if inv.tax_total is not None else (sum(components, Decimal("0")) if components else None)
    if inv.tax_total is not None and components:
        checks += 1
        if abs(sum(components, Decimal("0")) - inv.tax_total) > tol:
            issues.append(f"CGST + SGST + IGST = {rupees(sum(components, Decimal('0')))}, "
                          f"but total GST is {rupees(inv.tax_total)}")
    if inv.cgst is not None and inv.sgst is not None:
        checks += 1
        if abs(inv.cgst - inv.sgst) > tol:
            issues.append(f"CGST {rupees(inv.cgst)} and SGST {rupees(inv.sgst)} should be equal")
    if inv.subtotal is not None and tax is not None and inv.total is not None and not inv.amounts_include_tax:
        checks += 1
        if abs(inv.subtotal + tax - inv.total) > tol:
            issues.append(f"subtotal {rupees(inv.subtotal)} + GST {rupees(tax)} = {rupees(inv.subtotal + tax)}, "
                          f"but the total is {rupees(inv.total)}")

    if issues:
        return RuleResult("EXT-MATH", STAGE, "hold", "Arithmetic does not add up: " + "; ".join(issues) + ".",
                          {"issues": issues, "tolerance": tol}, ACTION_CHECK_PDF)
    if checks == 0:
        return None  # nothing to check; missing fields are already held by EXT-MISSING-FIELD
    return RuleResult("EXT-MATH", STAGE, "pass",
                      f"Arithmetic consistent ({checks} checks: line math, subtotal, GST, total).",
                      {"checks": checks, "tolerance": tol})


def _bill_to(inv: NormInvoice) -> RuleResult:
    company = get_policy().company
    if inv.buyer_gstin is None:
        return RuleResult("EXT-BILL-TO", STAGE, "info", "Bill-to GSTIN not printed; could not confirm the invoice is addressed to us.")
    if inv.buyer_gstin != normalise_gstin(company.gstin):
        return RuleResult("EXT-BILL-TO", STAGE, "hold",
                          f"Invoice is billed to GSTIN {inv.buyer_gstin}, not {company.name} ({company.gstin}).",
                          {"expected": company.gstin, "actual": inv.buyer_gstin},
                          "AP clerk: return to vendor; the invoice is addressed to another entity.")
    return RuleResult("EXT-BILL-TO", STAGE, "pass", f"Billed to {company.name} (GSTIN matches).")


def _grounding(ex: InvoiceExtraction, inv: NormInvoice, pdf_text: str, is_scanned: bool) -> RuleResult:
    if is_scanned:
        return RuleResult("EXT-GROUNDING", STAGE, "info",
                          "Scanned document: no text layer to check values against; relying on arithmetic and format checks.")
    text_squashed = squash(pdf_text)
    text_numbers = numbers_in_text(pdf_text)
    checked, missing = 0, []

    for label, raw in (("invoice number", ex.invoice_number), ("vendor GSTIN", ex.vendor_gstin),
                       ("PO reference", ex.po_reference), ("bank account", ex.bank_account_number)):
        if raw:
            checked += 1
            if squash(raw) not in text_squashed:
                missing.append(f"{label} '{raw}'")

    amounts = [("subtotal", inv.subtotal), ("total", inv.total),
               ("CGST", inv.cgst), ("SGST", inv.sgst), ("IGST", inv.igst)]
    for line in inv.lines:
        amounts += [(f"line {line.index} rate", line.unit_price), (f"line {line.index} amount", line.amount)]
    for label, value in amounts:
        if value is not None:
            checked += 1
            if value not in text_numbers:
                missing.append(f"{label} {rupees(value)}")

    # GST total: often not printed as its own line. Accept it ONLY if it is printed, or if it
    # equals the sum of GST components that are themselves verified in the text ("derived").
    derived = []
    if inv.tax_total is not None:
        checked += 1
        components = [c for c in (inv.cgst, inv.sgst, inv.igst) if c is not None]
        components_grounded = components and all(c in text_numbers for c in components)
        if inv.tax_total in text_numbers:
            pass
        elif components_grounded and sum(components, Decimal("0")) == inv.tax_total:
            derived.append(f"GST total {rupees(inv.tax_total)} (not printed; equals the verified CGST/SGST/IGST lines)")
        else:
            missing.append(f"GST total {rupees(inv.tax_total)}")

    if missing:
        return RuleResult("EXT-UNGROUNDED", STAGE, "hold",
                          "Not found in the document's text (possible misread): " + "; ".join(missing) + ".",
                          {"not_found": missing, "checked": checked}, ACTION_CHECK_PDF)
    note = f" Derived, not printed: {'; '.join(derived)}." if derived else ""
    return RuleResult("EXT-GROUNDING", STAGE, "pass",
                      f"All {checked} extracted key values verified against the document text.{note}",
                      {"checked": checked, "derived": derived})


def _model_confidence(ex: InvoiceExtraction) -> RuleResult:
    flagged = [f for f in ex.low_confidence_fields if f]
    critical = [f for f in flagged if f in CRITICAL_FIELDS or f.startswith("line")]
    if critical:
        return RuleResult("EXT-LOW-CONFIDENCE", STAGE, "hold",
                          "The reader flagged these fields as unclear: " + ", ".join(critical) + ".",
                          {"fields": critical}, ACTION_CHECK_PDF)
    if flagged:
        return RuleResult("EXT-LOW-CONFIDENCE", STAGE, "info",
                          "Minor fields flagged as unclear: " + ", ".join(flagged) + ".", {"fields": flagged})
    return RuleResult("EXT-CONFIDENCE", STAGE, "pass", "Reader reported no unclear fields.")
