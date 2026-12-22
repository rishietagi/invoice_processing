"""Generates the demo invoice PDFs into samples/ (repo root).

    python -m scripts.make_samples

Each sample is a deliberate variation of a spec; see the comment on each one.
Phase 5 builds the happy path only; edge-case samples are added in Phase 6.
"""

from decimal import Decimal as D

from app.config import REPO_ROOT

from .invoice_pdf import InvoiceSpec, Line, render_invoice, totals

SAMPLES_DIR = REPO_ROOT / "samples"

APEX = dict(
    vendor_name="Apex Office Supplies Pvt Ltd",
    vendor_address="No. 14, 2nd Cross, Peenya Industrial Area, Bengaluru, Karnataka 560058",
    vendor_gstin="29AABCA4521K1ZQ",
    vendor_phone="+91 80 5550 0101",
    bank_name="HDFC Bank",
    bank_account="50200041873321",
    bank_ifsc="HDFC0004521",
)

SAMPLES: dict[str, InvoiceSpec] = {
    # HAPPY PATH: matches PO-4471 exactly, except pens billed at 121.20 vs PO 120.00 (+1%).
    # Overcharge = 1.20 x 50 = Rs 60; limit = min(2% of 6,000 = 120, 500) = 120 -> within tolerance -> APPROVE.
    "01_happy_path_apex_INV-0042.pdf": InvoiceSpec(
        **APEX,
        invoice_number="INV-0042",
        invoice_date="15-12-2026",
        due_date="14-01-2027",
        po_number="PO-4471",
        lines=[
            Line("A4 copier paper 75 GSM (ream of 500 sheets)", "4802", D(200), "ream", D("250.00"), "AOS-PPR-A4"),
            Line("Ballpoint pens blue (box of 50)", "9608", D(50), "box", D("121.20"), "AOS-PEN-BLU"),
            Line("Heavy-duty stapler 24/6", "8472", D(20), "pcs", D("180.00"), "AOS-STP-24"),
        ],
    ),
}


def main() -> None:
    SAMPLES_DIR.mkdir(exist_ok=True)
    for name, spec in SAMPLES.items():
        (SAMPLES_DIR / name).write_bytes(render_invoice(spec))
        t = totals(spec)
        print(f"{name}: subtotal {t['subtotal']}, GST {t['tax']}, total {t['total']}")


if __name__ == "__main__":
    main()
