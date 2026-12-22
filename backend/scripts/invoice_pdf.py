"""Renders realistic Indian GST tax-invoice PDFs from a simple spec (test data only).

One renderer, many specs: the happy path and every edge-case invoice are variations of a
spec dict, so differences between test files are deliberate and easy to explain.
"""

import io
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.formatting import fmt_inr

BUYER = {
    "name": "Meridian Retail Pvt Ltd",
    "address": "4th Floor, Prestige Arcade, Residency Road, Bengaluru, Karnataka 560025",
    "gstin": "29AAGCM7310P1ZY",
}

TWO = Decimal("0.01")


@dataclass
class Line:
    description: str
    hsn: str
    quantity: Decimal
    uom: str
    rate: Decimal
    item_code: str | None = None

    @property
    def amount(self) -> Decimal:
        return (self.quantity * self.rate).quantize(TWO, ROUND_HALF_UP)


@dataclass
class InvoiceSpec:
    vendor_name: str
    vendor_address: str
    vendor_gstin: str
    vendor_phone: str
    invoice_number: str | None
    invoice_date: str
    due_date: str | None
    po_number: str | None
    lines: list[Line]
    gst_rate: Decimal = Decimal("18")
    intra_state: bool = True  # True -> CGST + SGST, False -> IGST
    bank_name: str | None = None
    bank_account: str | None = None
    bank_ifsc: str | None = None
    service_period: str | None = None
    notes: list[str] = field(default_factory=list)


_ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen "
         "Fifteen Sixteen Seventeen Eighteen Nineteen").split()
_TENS = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def _words_below_1000(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(f"{_ONES[n // 100]} Hundred")
        n %= 100
    if n >= 20:
        parts.append(_TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else ""))
    elif n:
        parts.append(_ONES[n])
    return " ".join(parts)


def amount_in_words(value: Decimal) -> str:
    """Indian system (crore / lakh / thousand): 70398.80 -> 'Seventy Thousand ... and Eighty Paise Only'."""
    value = value.quantize(TWO, ROUND_HALF_UP)
    rupees, paise = int(value), int((value - int(value)) * 100)
    parts, n = [], rupees
    for divisor, label in ((10_000_000, "Crore"), (100_000, "Lakh"), (1000, "Thousand")):
        if n >= divisor:
            parts.append(f"{_words_below_1000(n // divisor)} {label}")
            n %= divisor
    if n:
        parts.append(_words_below_1000(n))
    text = "Rupees " + (" ".join(parts) if parts else "Zero")
    if paise:
        text += f" and {_words_below_1000(paise)} Paise"
    return text + " Only"


def totals(spec: InvoiceSpec) -> dict[str, Decimal]:
    subtotal = sum((line.amount for line in spec.lines), Decimal("0"))
    if spec.intra_state:
        half = (subtotal * spec.gst_rate / 2 / 100).quantize(TWO, ROUND_HALF_UP)
        cgst = sgst = half
        igst = Decimal("0")
    else:
        cgst = sgst = Decimal("0")
        igst = (subtotal * spec.gst_rate / 100).quantize(TWO, ROUND_HALF_UP)
    tax = cgst + sgst + igst
    return {"subtotal": subtotal, "cgst": cgst, "sgst": sgst, "igst": igst, "tax": tax, "total": subtotal + tax}


def render_scanned(spec: InvoiceSpec, dpi: int = 150, seed: int = 7) -> bytes:
    """A realistic SCAN: the invoice rasterised to a greyscale image, slightly rotated, with sensor noise,
    a little blur and JPEG compression, saved as an IMAGE-ONLY PDF (no text layer at all)."""
    import random

    import pdfplumber
    from PIL import Image, ImageEnhance, ImageFilter

    with pdfplumber.open(io.BytesIO(render_invoice(spec))) as pdf:
        page = pdf.pages[0].to_image(resolution=dpi).original.convert("L")
    rng = random.Random(seed)
    page = page.rotate(rng.uniform(0.5, 0.9), resample=Image.BICUBIC, expand=False, fillcolor=255)
    noise = Image.effect_noise(page.size, 18).convert("L")
    page = Image.blend(page, noise, 0.06)
    page = page.filter(ImageFilter.GaussianBlur(0.6))
    page = ImageEnhance.Contrast(page).enhance(1.15)
    page = ImageEnhance.Brightness(page).enhance(0.97)
    jpeg = io.BytesIO()
    page.save(jpeg, "JPEG", quality=55)
    jpeg.seek(0)
    out = io.BytesIO()
    Image.open(jpeg).save(out, "PDF", resolution=dpi)
    return out.getvalue()


def render_invoice(spec: InvoiceSpec) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
        title=f"Invoice {spec.invoice_number or ''}", author=spec.vendor_name,
    )
    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=8.5, leading=11)
    small_right = ParagraphStyle("small_right", parent=small, alignment=TA_RIGHT)
    vendor_style = ParagraphStyle("vendor", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=15, leading=18)
    title_style = ParagraphStyle("title", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=13, alignment=TA_RIGHT)
    grey = colors.HexColor("#555555")
    rule = colors.HexColor("#B8BCC2")

    story = []

    # Header: vendor block (left) + document title (right)
    vendor_block = [
        Paragraph(spec.vendor_name, vendor_style),
        Paragraph(spec.vendor_address, small),
        Paragraph(f"GSTIN: <b>{spec.vendor_gstin}</b> &nbsp;&nbsp; Phone: {spec.vendor_phone}", small),
    ]
    header = Table([[vendor_block, Paragraph("TAX INVOICE", title_style)]], colWidths=[125 * mm, 53 * mm])
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 1, rule),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story += [header, Spacer(1, 6)]

    # Bill-to (left) + invoice meta (right)
    meta_rows = [
        ("Invoice No.", spec.invoice_number),
        ("Invoice Date", spec.invoice_date),
        ("Due Date", spec.due_date),
        ("PO Number", spec.po_number),
        ("Place of Supply", "Karnataka (29)"),
        ("Service Period", spec.service_period),
    ]
    meta = Table(
        [[Paragraph(k, small), Paragraph(f"<b>{v}</b>", small)] for k, v in meta_rows if v],
        colWidths=[28 * mm, 42 * mm],
    )
    meta.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    bill_to = [
        Paragraph("<b>Bill To</b>", small),
        Paragraph(BUYER["name"], small),
        Paragraph(BUYER["address"], small),
        Paragraph(f"GSTIN: {BUYER['gstin']}", small),
    ]
    parties = Table([[bill_to, meta]], colWidths=[108 * mm, 70 * mm])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [parties, Spacer(1, 8)]

    # Line items
    head = ["#", "Description", "Item Code", "HSN/SAC", "Qty", "UOM", "Rate (INR)", "Amount (INR)"]
    rows = [head]
    for i, line in enumerate(spec.lines, start=1):
        rows.append([
            str(i), Paragraph(line.description, small), line.item_code or "-", line.hsn,
            f"{line.quantity.normalize():f}", line.uom, fmt_inr(line.rate), fmt_inr(line.amount),
        ])
    items = Table(rows, colWidths=[7 * mm, 62 * mm, 24 * mm, 16 * mm, 13 * mm, 13 * mm, 20 * mm, 23 * mm], repeatRows=1)
    items.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF0F3")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, rule),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, rule),
        ("ALIGN", (4, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story += [items, Spacer(1, 6)]

    # Totals
    t = totals(spec)
    half_rate = f"{(spec.gst_rate / 2).normalize():f}"
    total_rows = [["Taxable Value", fmt_inr(t["subtotal"])]]
    if spec.intra_state:
        total_rows += [[f"CGST @ {half_rate}%", fmt_inr(t["cgst"])], [f"SGST @ {half_rate}%", fmt_inr(t["sgst"])]]
    else:
        total_rows += [[f"IGST @ {spec.gst_rate.normalize():f}%", fmt_inr(t["igst"])]]
    total_rows += [["Grand Total (INR)", fmt_inr(t["total"])]]
    totals_table = Table(total_rows, colWidths=[40 * mm, 30 * mm], hAlign="RIGHT")
    totals_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.black),
    ]))
    story += [totals_table, Spacer(1, 4)]
    story.append(Paragraph(f"<b>Amount in words:</b> {amount_in_words(t['total'])}", small))
    story.append(Spacer(1, 10))

    # Bank details + signature
    if spec.bank_account:
        bank = [
            Paragraph("<b>Bank Details for Payment</b>", small),
            Paragraph(f"Bank: {spec.bank_name}", small),
            Paragraph(f"A/c No.: {spec.bank_account}", small),
            Paragraph(f"IFSC: {spec.bank_ifsc}", small),
        ]
    else:
        bank = [Paragraph("", small)]
    sign = [Paragraph(f"For <b>{spec.vendor_name}</b>", small_right), Spacer(1, 18),
            Paragraph("Authorised Signatory", small_right)]
    footer = Table([[bank, sign]], colWidths=[100 * mm, 78 * mm])
    footer.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(footer)

    for note in spec.notes:
        story += [Spacer(1, 6), Paragraph(note, ParagraphStyle("note", parent=small, textColor=grey))]
    story += [Spacer(1, 8), Paragraph("This is a computer-generated invoice.", ParagraphStyle("f", parent=small, textColor=grey))]

    doc.build(story)
    return buffer.getvalue()
