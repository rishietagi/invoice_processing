"""Day 2 Gemini smoke test. Proves the riskiest integration works before we build on it.

    python -m scripts.gemini_smoke_test --list           # models this API key can use
    python -m scripts.gemini_smoke_test [--model NAME]   # one real PDF -> structured JSON extraction

The extraction test builds a small text invoice PDF in memory (reportlab), sends the PDF
bytes to Gemini with a JSON schema, and prints what came back plus timing.
This schema is deliberately minimal; the real extraction schema is designed in Phase 5.
"""

import argparse
import io
import sys
import time

from google import genai
from google.genai import types
from pydantic import BaseModel
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.config import get_settings

SKIP_WORDS = ("embedding", "tts", "audio", "image", "live", "veo", "imagen", "aqa", "robotics")


class SmokeLine(BaseModel):
    description: str | None
    quantity: str | None
    unit_price: str | None
    amount: str | None


class SmokeInvoice(BaseModel):
    vendor_name: str | None
    vendor_gstin: str | None
    invoice_number: str | None
    invoice_date: str | None
    po_reference: str | None
    subtotal: str | None
    tax_total: str | None
    total: str | None
    line_items: list[SmokeLine]


PROMPT = (
    "Extract the invoice fields into the JSON schema. Copy values exactly as printed. "
    "Amounts as plain numbers without currency symbols or thousands separators. "
    "If a field is not on the document, return null. Never guess."
)


def make_client() -> genai.Client:
    key = get_settings().gemini_api_key.strip().strip("'\"")
    if not key:
        sys.exit("GEMINI_API_KEY is empty in .env")
    return genai.Client(api_key=key)


def list_models(client: genai.Client) -> list[str]:
    names = []
    for model in client.models.list():
        actions = getattr(model, "supported_actions", None) or []
        if actions and "generateContent" not in actions:
            continue
        name = model.name.removeprefix("models/")
        if any(word in name.lower() for word in SKIP_WORDS):
            continue
        names.append(name)
    return sorted(names)


def build_sample_pdf() -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    lines = [
        "TAX INVOICE",
        "Apex Office Supplies Pvt Ltd   GSTIN: 29AABCA4521K1ZQ",
        "Invoice No: INV-0042        Invoice Date: 15-12-2026",
        "PO Ref: PO-4471",
        "",
        "Description                         Qty   Rate     Amount",
        "A4 copier paper 75 GSM (ream)       200   250.00   50,000.00",
        "Ballpoint pens blue (box of 50)      50   121.20    6,060.00",
        "Heavy-duty stapler 24/6              20   180.00    3,600.00",
        "",
        "Subtotal                                          59,660.00",
        "CGST 9%                                            5,369.40",
        "SGST 9%                                            5,369.40",
        "Total (INR)                                       70,398.80",
    ]
    y = 800
    for line in lines:
        pdf.drawString(50, y, line)
        y -= 18
    pdf.save()
    return buffer.getvalue()


def extract(client: genai.Client, model: str) -> None:
    pdf_bytes = build_sample_pdf()
    started = time.perf_counter()
    response = client.models.generate_content(
        model=model,
        contents=[types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"), PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=SmokeInvoice,
            temperature=0,
        ),
    )
    elapsed = time.perf_counter() - started
    parsed = response.parsed
    if not isinstance(parsed, SmokeInvoice):
        parsed = SmokeInvoice.model_validate_json(response.text)
    print(f"Model: {model}   time: {elapsed:.1f}s   PDF size: {len(pdf_bytes)} bytes")
    print(parsed.model_dump_json(indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true", help="list usable text models")
    parser.add_argument("--model", help="model to test (default: GEMINI_MODEL from .env)")
    args = parser.parse_args()

    client = make_client()
    if args.list:
        for name in list_models(client):
            print(name)
        return

    model = args.model or get_settings().gemini_model.strip().strip("'\"")
    if not model:
        sys.exit("No model given. Run with --list, then pass --model NAME or set GEMINI_MODEL.")
    extract(client, model)


if __name__ == "__main__":
    main()
