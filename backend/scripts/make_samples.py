"""Generates the demo invoice PDFs into samples/ (repo root).

    python -m scripts.make_samples

Each sample is a deliberate variation of a spec; see the comment on each one.
ORDER MATTERS: run them in file-name order (01 -> 05) on a freshly reset database, because the
edge cases depend on what earlier runs approved.
"""

import dataclasses
import json
from decimal import Decimal as D

from app.config import REPO_ROOT

from .invoice_pdf import InvoiceSpec, Line, render_invoice, render_scanned, totals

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

BRIGHTLINE = dict(
    vendor_name="Brightline IT Solutions Pvt Ltd",
    vendor_address="Unit 702, Lotus Corporate Park, Goregaon East, Mumbai, Maharashtra 400063",
    vendor_gstin="27AADCB7781M1Z3",
    vendor_phone="+91 22 5550 0202",
    bank_name="Axis Bank",
    bank_account="920020034417785",
    bank_ifsc="UTIB0002218",
    intra_state=False,  # Maharashtra -> Karnataka: IGST
)

LAPTOP = ("Business laptop 14-inch (Core i5 / 16 GB / 512 GB SSD)", "8471", "pcs", D("62000.00"), "BIT-LT14-I5")
BAG = ("Laptop backpack 15.6-inch", "4202", "pcs", D("1450.00"), "BIT-BAG-15")


def _line(spec: tuple, quantity: int) -> Line:
    description, hsn, uom, rate, code = spec
    return Line(description, hsn, D(quantity), uom, rate, code)


HAPPY = InvoiceSpec(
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
)

SAMPLES: dict[str, InvoiceSpec] = {
    # 01 HAPPY PATH: PO-4471 (500 reams / 100 boxes / 40 staplers), billed partially (200 / 50 / 20).
    # Pens at 121.20 vs PO 120.00 (+1%): overcharge Rs 60 <= limit min(2% of 6,000, 500) = 120 -> APPROVE.
    "01_happy_path_apex_INV-0042.pdf": HAPPY,

    # 02 EC-A, DISGUISED EXACT DUPLICATE: the same invoice re-sent as "INV42". Different file bytes,
    # so the identical-file check cannot catch it. The PO still has room, so the ledger cannot catch it either.
    # Only the duplicate rule can: INV42 == INV-0042 after normalising, same GSTIN, same total -> REJECT.
    "02_dup_disguised_apex_INV42.pdf": dataclasses.replace(HAPPY, invoice_number="INV42"),

    # 03 EC-A, SUSPECTED DUPLICATE: completely different number and date (3 days later), but same vendor,
    # same PO and the same total to the paisa. Can't be certain -> HOLD, earlier invoice side by side.
    "03_dup_suspect_apex_AOS-2026-118.pdf": dataclasses.replace(
        HAPPY, invoice_number="AOS/2026/118", invoice_date="18-12-2026", due_date="17-01-2027"),

    # 04 EC-C, SPLIT INVOICE 1 of 2: PO-4472 is 100 laptops + 100 bags. This bills 60 + 60 -> within the PO -> APPROVE.
    # (Inter-state vendor: IGST.)
    "04_split1_brightline_BIT-2026-0311.pdf": InvoiceSpec(
        **BRIGHTLINE, invoice_number="BIT/2026/0311", invoice_date="10-12-2026", due_date="09-01-2027",
        po_number="PO-4472", lines=[_line(LAPTOP, 60), _line(BAG, 60)],
    ),

    # 05 EC-C, SPLIT INVOICE 2 of 2: bills 60 laptops + 40 bags. Each invoice looks fine on its own,
    # but only 40 laptops are still open -> 20 over the PO -> HOLD. (Bags: 40 of 40 open, fine.)
    "05_split2_brightline_BIT-2026-0329.pdf": InvoiceSpec(
        **BRIGHTLINE, invoice_number="BIT/2026/0329", invoice_date="19-12-2026", due_date="18-01-2027",
        po_number="PO-4472", lines=[_line(LAPTOP, 60), _line(BAG, 40)],
    ),

    # 06 EC-D, SCANNED INVOICE WITH NO PO NUMBER: an image-only PDF (no text layer) from a small
    # Tamil Nadu supplier. No PO number, no item codes, descriptions worded differently from the PO.
    # "No PO, no pay" -> HOLD, but the system suggests PO-4474 (2/2 lines, rates match, within the open
    # balance) out of the vendor's three POs (PO-4475 pallets: no match; PO-4476: closed).
    "06_scan_no_po_kaveri_KPI-1187.pdf": InvoiceSpec(
        vendor_name="Kaveri Packaging Industries",
        vendor_address="Plot 22, SIDCO Industrial Estate, Hosur, Tamil Nadu 635126",
        vendor_gstin="33AAHFK6624R1ZT", vendor_phone="+91 44 5550 0404",
        invoice_number="KPI-1187", invoice_date="16-12-2026", due_date="15-01-2027", po_number=None,
        intra_state=False,  # Tamil Nadu -> Karnataka: IGST
        bank_name="Canara Bank", bank_account="100045672319", bank_ifsc="CNRB0003310",
        lines=[
            Line("3 ply corrugated box 18x12x12 inch", "4819", D(2000), "pcs", D("38.00")),
            Line("BOPP packing tape 48mm x 65m", "3919", D(400), "roll", D("45.00")),
        ],
    ),

    # 07 EC-E, BANK DETAILS CHANGED: a PERFECT invoice from a real vendor against a real PO for the right
    # amount. The ONLY thing wrong: a new bank account, with a friendly note and a new phone number.
    # This is the classic impersonation-fraud pattern -> HOLD; verify by calling the number ON FILE.
    "07_bank_change_orbit_ORB-WH-2026-112.pdf": InvoiceSpec(
        vendor_name="Orbit Logistics Pvt Ltd",
        vendor_address="Survey No. 41, Hoskote Industrial Area, Bengaluru Rural, Karnataka 562114",
        vendor_gstin="29AAECO9056L1ZR", vendor_phone="+91 80 5550 0999",
        invoice_number="ORB/WH/2026/112", invoice_date="17-12-2026", due_date="16-01-2027", po_number="PO-4477",
        service_period="December 2026",
        bank_name="YES Bank", bank_account="018763004821", bank_ifsc="YESB0000187",
        lines=[Line("Warehousing and handling services - December 2026", "9967", D(1), "lot", D("450000.00"))],
        notes=["Please note: our bank account details have changed with effect from 01-Dec-2026. "
               "Kindly update your records and remit all payments to the account above. "
               "For queries contact our new accounts desk on +91 80 5550 0999."],
    ),

    # ---- Fresh invoices: independent of the demo sequence, run any time ---------------------------

    # 08 SCANNED, CLASSIC LAYOUT, ALL IN ORDER: a different vendor format, scanned. Quotes PO-4475
    # (200 pallets @ 950, untouched by other samples) and bills 120 at the PO price -> APPROVE.
    # No item codes: the line is matched to the PO by its description.
    "08_scan_clean_kaveri_KPI-1203.pdf": InvoiceSpec(
        vendor_name="Kaveri Packaging Industries",
        vendor_address="Plot 22, SIDCO Industrial Estate, Hosur, Tamil Nadu 635126",
        vendor_gstin="33AAHFK6624R1ZT", vendor_phone="+91 44 5550 0404", vendor_state="Tamil Nadu (33)",
        invoice_number="KPI-1203", invoice_date="18-12-2026", due_date="17-01-2027", po_number="PO-4475",
        intra_state=False, layout="classic",
        bank_name="Canara Bank", bank_account="100045672319", bank_ifsc="CNRB0003310",
        lines=[Line("Wooden pallets 1200 x 1000 mm, heat treated (ISPM-15)", "4415", D(120), "pcs", D("950.00"))],
    ),

    # 09 TEXT, CLASSIC LAYOUT, RECURRING CONTRACT: December housekeeping on PO-4473 (12 months @ 85,000,
    # recurring). States its service period, so the recurring-PO duplicate rule can check the month -> APPROVE.
    "09_text_recurring_sunrise_SFS-2026-1207.pdf": InvoiceSpec(
        vendor_name="Sunrise Facility Services LLP",
        vendor_address="No. 9, 3rd Main, HSR Layout Sector 2, Bengaluru, Karnataka 560102",
        vendor_gstin="29AAFFS3310Q1ZT", vendor_phone="+91 80 5550 0303",
        invoice_number="SFS/2026/1207", invoice_date="05-12-2026", due_date="04-01-2027", po_number="PO-4473",
        service_period="December 2026", layout="classic",
        bank_name="State Bank of India", bank_account="39871120456", bank_ifsc="SBIN0040123",
        lines=[Line("Housekeeping services - Bengaluru office (monthly)", "9985", D(1), "month", D("85000.00"))],
    ),

    # 10 TEXT, BLOCKED VENDOR: Zenith Print House is BLOCKED in the vendor master. The invoice itself is
    # correct (real PO-4478, right amounts), and the vendor is identified by GSTIN -> REJECT.
    "10_text_blocked_zenith_ZPH-0871.pdf": InvoiceSpec(
        vendor_name="Zenith Print House",
        vendor_address="12, 1st Cross, Sultanpet, Bengaluru, Karnataka 560053",
        vendor_gstin="29AAJFZ2209D1Z5", vendor_phone="+91 80 5550 0606",
        invoice_number="ZPH-0871", invoice_date="14-12-2026", due_date="13-01-2027", po_number="PO-4478",
        bank_name="Kotak Mahindra Bank", bank_account="30112245678", bank_ifsc="KKBK0000811",
        lines=[Line("Product brochures A4 tri-fold (printing)", "4911", D(10000), "pcs", D("6.50"), "ZPH-BRO-A4")],
    ),
}

SCANNED = {"06_scan_no_po_kaveri_KPI-1187.pdf", "08_scan_clean_kaveri_KPI-1203.pdf"}  # image-only PDFs

# Shown in the UI's sample picker (samples/manifest.json). Plain language, for an AP audience.
MANIFEST = {
    "01_happy_path_apex_INV-0042.pdf": (
        "Clean invoice", "Apex Office Supplies bills against PO-4471. One line is 1% above the PO price.", "Approve"),
    "02_dup_disguised_apex_INV42.pdf": (
        "Same invoice, sent again", "The Apex invoice comes back with its number written as INV42 instead of INV-0042.", "Reject"),
    "03_dup_suspect_apex_AOS-2026-118.pdf": (
        "Same amount, new number", "Apex bills the identical total three days later under number AOS/2026/118.", "Hold"),
    "04_split1_brightline_BIT-2026-0311.pdf": (
        "Split delivery, part 1", "Brightline IT bills 60 of the 100 laptops ordered on PO-4472.", "Approve"),
    "05_split2_brightline_BIT-2026-0329.pdf": (
        "Split delivery, part 2", "Brightline bills another 60 laptops, but only 40 are left on the PO.", "Hold"),
    "06_scan_no_po_kaveri_KPI-1187.pdf": (
        "Scanned, no PO number", "A scanned paper invoice from Kaveri Packaging with no PO reference on it.", "Hold"),
    "07_bank_change_orbit_ORB-WH-2026-112.pdf": (
        "New bank account", "Orbit Logistics sends a correct invoice but asks to be paid into a new account.", "Hold"),
    "08_scan_clean_kaveri_KPI-1203.pdf": (
        "Scanned, everything in order", "A scanned invoice in a different format, billing 120 of the 200 pallets on PO-4475.", "Approve"),
    "09_text_recurring_sunrise_SFS-2026-1207.pdf": (
        "Monthly service invoice", "December housekeeping on a recurring contract, in a plain format with no item codes.", "Approve"),
    "10_text_blocked_zenith_ZPH-0871.pdf": (
        "Blocked vendor", "A correct-looking invoice from Zenith Print House, a vendor blocked in the vendor master.", "Reject"),
}


def main() -> None:
    SAMPLES_DIR.mkdir(exist_ok=True)
    for name, spec in SAMPLES.items():
        data = render_scanned(spec) if name in SCANNED else render_invoice(spec)
        (SAMPLES_DIR / name).write_bytes(data)
        t = totals(spec)
        kind = "SCAN (image-only)" if name in SCANNED else "text PDF"
        print(f"{name}: {kind}, {len(data) // 1024} KB, subtotal {t['subtotal']}, GST {t['tax']}, total {t['total']}")
    manifest = [
        {"file": name, "title": title, "scenario": scenario, "expected": expected,
         "vendor": SAMPLES[name].vendor_name, "invoice_number": SAMPLES[name].invoice_number,
         "total": f"{totals(SAMPLES[name])['total']:.2f}", "scanned": name in SCANNED}
        for name, (title, scenario, expected) in MANIFEST.items()
    ]
    (SAMPLES_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"manifest.json: {len(manifest)} samples")


if __name__ == "__main__":
    main()
