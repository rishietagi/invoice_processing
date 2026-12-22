"""Shared fixtures: master data built from the SAME seed CSVs the database uses, the happy-path
extraction (exactly what Gemini returned for samples/01_happy_path_apex_INV-0042.pdf), and that
PDF's real text layer. No database, no AI: the rules are pure functions."""

import csv
from datetime import date
from decimal import Decimal

import pytest

from app.config import DATA_DIR
from app.extraction.pdf_reader import read_pdf
from app.extraction.schema import ExtractedLine, InvoiceExtraction
from app.rules.context import MasterData, PoLineRecord, PoRecord, PriorInvoice, VendorRecord
from scripts.invoice_pdf import render_invoice
from scripts.make_samples import SAMPLES

TODAY = date(2026, 12, 22)
HAPPY_FILE = "01_happy_path_apex_INV-0042.pdf"


def _rows(name: str) -> list[dict[str, str]]:
    with open(DATA_DIR / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def build_master(open_overrides: dict[tuple[str, int], Decimal] | None = None) -> MasterData:
    """open_overrides: {(po_number, line_no): open_qty} to simulate earlier approved invoices."""
    open_overrides = open_overrides or {}
    gstins: dict[str, list[str]] = {}
    for row in _rows("vendor_gstins.csv"):
        gstins.setdefault(row["vendor_code"], []).append(row["gstin"])
    vendors, vendor_ids = [], {}
    for i, row in enumerate(_rows("vendors.csv"), start=1):
        vendor_ids[row["vendor_code"]] = i
        vendors.append(VendorRecord(
            id=i, code=row["vendor_code"], legal_name=row["legal_name"],
            aliases=tuple(a for a in row["aliases"].split("|") if a), status=row["status"],
            bank_account=row["bank_account_number"], bank_ifsc=row["bank_ifsc"],
            known_contact_phone=row["known_contact_phone"], gstins=tuple(gstins.get(row["vendor_code"], [])),
        ))
    lines_by_po: dict[str, list[dict[str, str]]] = {}
    for row in _rows("po_lines.csv"):
        lines_by_po.setdefault(row["po_number"], []).append(row)
    pos, line_id = [], 0
    for i, row in enumerate(_rows("purchase_orders.csv"), start=1):
        lines = []
        for ln in lines_by_po.get(row["po_number"], []):
            line_id += 1
            q, price = Decimal(ln["quantity"]), Decimal(ln["unit_price"])
            value = (q * price).quantize(Decimal("0.01"))
            open_qty = open_overrides.get((row["po_number"], int(ln["line_no"])), q)
            open_value = value if open_qty == q else (open_qty * price).quantize(Decimal("0.01"))
            lines.append(PoLineRecord(
                id=line_id, line_no=int(ln["line_no"]), item_code=ln["item_code"] or None, description=ln["description"],
                billing_basis=ln["billing_basis"], quantity=q, uom=ln["uom"], unit_price=price,
                gst_rate=Decimal(ln["gst_rate"]), line_value=value, open_qty=open_qty, open_value=open_value,
            ))
        pos.append(PoRecord(
            id=i, po_number=row["po_number"], vendor_id=vendor_ids[row["vendor_code"]], status=row["status"],
            is_recurring=row["is_recurring"] == "true", currency=row["currency"], buyer_name=row["buyer_name"],
            lines=tuple(lines),
        ))
    return MasterData(vendors, pos)


@pytest.fixture
def master() -> MasterData:
    return build_master()


@pytest.fixture(scope="session")
def happy_text() -> str:
    return read_pdf(render_invoice(SAMPLES[HAPPY_FILE])).text


@pytest.fixture
def happy() -> InvoiceExtraction:
    return happy_extraction()


def happy_extraction() -> InvoiceExtraction:
    """Exactly what gemini-3.5-flash-lite returned for the happy-path PDF in step 5.1."""
    return InvoiceExtraction(
        document_type="invoice", vendor_name="Apex Office Supplies Pvt Ltd", vendor_gstin="29AABCA4521K1ZQ",
        buyer_name="Meridian Retail Pvt Ltd", buyer_gstin="29AAGCM7310P1ZY", invoice_number="INV-0042",
        invoice_date="15-12-2026", due_date="14-01-2027", po_reference="PO-4471", currency="INR",
        amounts_include_tax=False, subtotal="59660.00", cgst_amount="5369.40", sgst_amount="5369.40",
        igst_amount=None, tax_total="10738.80", total="70398.80", bank_account_number="50200041873321",
        bank_ifsc="HDFC0004521", bank_name="HDFC Bank", service_period=None,
        line_items=[
            ExtractedLine(description="A4 copier paper 75 GSM (ream of 500 sheets)", item_code="AOS-PPR-A4", hsn_sac="4802",
                          quantity="200", uom="ream", unit_price="250.00", amount="50000.00", gst_rate=None),
            ExtractedLine(description="Ballpoint pens blue (box of 50)", item_code="AOS-PEN-BLU", hsn_sac="9608",
                          quantity="50", uom="box", unit_price="121.20", amount="6060.00", gst_rate=None),
            ExtractedLine(description="Heavy-duty stapler 24/6", item_code="AOS-STP-24", hsn_sac="8472",
                          quantity="20", uom="pcs", unit_price="180.00", amount="3600.00", gst_rate=None),
        ],
        low_confidence_fields=[], other_notes=None,
    )


def prior(run_id: int, *, vendor_id: int = 1, number: str = "INV42", total: str = "70398.80",
          outcome: str | None = "approved", file_hash: str = "x", po_id: int | None = 1,
          invoice_date: date = date(2026, 12, 15), service_period: str | None = None,
          raw_number: str | None = None) -> PriorInvoice:
    return PriorInvoice(run_id=run_id, vendor_id=vendor_id, invoice_number_norm=number, total=Decimal(total),
                        invoice_date=invoice_date, po_id=po_id, final_outcome=outcome, file_hash=file_hash,
                        service_period=service_period, invoice_number_raw=raw_number or number)


def extraction_from_spec(spec) -> InvoiceExtraction:
    """What a perfect reader would return for a sample spec (used to test edge cases offline)."""
    from scripts.invoice_pdf import totals
    t = totals(spec)
    money = lambda v: f"{v:.2f}" if v else None  # noqa: E731
    return InvoiceExtraction(
        document_type="invoice", vendor_name=spec.vendor_name, vendor_gstin=spec.vendor_gstin,
        buyer_name="Meridian Retail Pvt Ltd", buyer_gstin="29AAGCM7310P1ZY", invoice_number=spec.invoice_number,
        invoice_date=spec.invoice_date, due_date=spec.due_date, po_reference=spec.po_number, currency="INR",
        amounts_include_tax=False, subtotal=money(t["subtotal"]), cgst_amount=money(t["cgst"]),
        sgst_amount=money(t["sgst"]), igst_amount=money(t["igst"]), tax_total=None, total=money(t["total"]),
        bank_account_number=spec.bank_account, bank_ifsc=spec.bank_ifsc, bank_name=spec.bank_name,
        service_period=spec.service_period,
        line_items=[ExtractedLine(description=ln.description, item_code=ln.item_code, hsn_sac=ln.hsn,
                                  quantity=f"{ln.quantity}", uom=ln.uom, unit_price=f"{ln.rate:.2f}",
                                  amount=f"{ln.amount:.2f}", gst_rate=None) for ln in spec.lines],
        low_confidence_fields=[], other_notes=None,
    )


def sample_text(name: str) -> str:
    return read_pdf(render_invoice(SAMPLES[name])).text
