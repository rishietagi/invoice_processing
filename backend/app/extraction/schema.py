"""The extraction contract: the fixed "form" Gemini fills in for every invoice (D-019).

The schema fixes the OUTPUT, not the input layout:
  * every field is nullable: "not on the document" comes back as null, never a guess;
  * line_items is a list of any length (one bundled line or fifty);
  * document_type catches things that are not invoices;
  * other_notes captures anything unexpected (display only, never used by rules).

Amounts and dates are extracted as strings exactly as printed. Deterministic code converts
them (amounts to Decimal, dates with Indian day-first rules), so the model never does
arithmetic or date interpretation.
"""

from typing import Literal

from pydantic import BaseModel, Field


class ExtractedLine(BaseModel):
    description: str | None = Field(description="Line description exactly as printed")
    item_code: str | None = Field(description="Vendor item / SKU code if printed, else null")
    hsn_sac: str | None = Field(description="HSN or SAC code if printed, else null")
    quantity: str | None = Field(description="Quantity as printed")
    uom: str | None = Field(description="Unit of measure as printed (pcs, box, month...)")
    unit_price: str | None = Field(description="Unit rate as printed, before tax")
    amount: str | None = Field(description="Line amount as printed")
    gst_rate: str | None = Field(
        description="GST rate % ONLY if printed on this line itself (e.g. in a rate column of the line); "
        "null if the rate only appears in the tax summary (e.g. 'CGST @ 9%')"
    )


class InvoiceExtraction(BaseModel):
    document_type: Literal["invoice", "credit_note", "other"] = Field(
        description="'invoice' for a tax invoice/bill; 'credit_note' for credit/debit notes; "
        "'other' for quotes, statements, POs, receipts or anything that is not an invoice"
    )
    vendor_name: str | None = Field(description="Supplier (seller) legal name")
    vendor_gstin: str | None = Field(description="Supplier's 15-character GSTIN")
    buyer_name: str | None = Field(description="Bill-to company name")
    buyer_gstin: str | None = Field(description="Bill-to company's GSTIN")
    invoice_number: str | None = Field(description="Invoice number exactly as printed")
    invoice_date: str | None = Field(description="Invoice date exactly as printed")
    due_date: str | None = Field(description="Payment due date exactly as printed")
    po_reference: str | None = Field(
        description="Purchase order number exactly as printed; null if no PO number appears"
    )
    currency: str | None = Field(description="Currency code or symbol as printed (e.g. INR, Rs)")
    amounts_include_tax: bool | None = Field(
        description="true if line amounts already include GST, false if GST is added separately"
    )
    subtotal: str | None = Field(description="Taxable value / subtotal before GST, as printed")
    cgst_amount: str | None = Field(description="Total CGST amount as printed")
    sgst_amount: str | None = Field(description="Total SGST/UTGST amount as printed")
    igst_amount: str | None = Field(description="Total IGST amount as printed")
    tax_total: str | None = Field(
        description="Total GST amount ONLY if printed as its own figure; null if only CGST/SGST/IGST lines are printed"
    )
    total: str | None = Field(description="Grand total payable as printed")
    bank_account_number: str | None = Field(description="Supplier bank account number as printed")
    bank_ifsc: str | None = Field(description="Supplier bank IFSC code as printed")
    bank_name: str | None = Field(description="Supplier bank name as printed")
    service_period: str | None = Field(
        description="Billing/service period if printed (e.g. 'December 2026'), else null"
    )
    line_items: list[ExtractedLine] = Field(description="Every line item, in printed order")
    low_confidence_fields: list[str] = Field(
        description="Names of fields above that were hard to read (blurry, cut off, ambiguous)"
    )
    other_notes: str | None = Field(
        description="Anything unusual about the document worth a reviewer's attention"
    )


EXTRACTION_PROMPT = """You are reading a vendor invoice for an accounts-payable team in India.
Fill in the JSON schema from the attached document.

Rules:
- Copy every value EXACTLY as printed. Do not correct, reformat, calculate or infer values.
- Amounts: digits and decimal point only, no currency symbols or thousands separators
  (print "1,18,000.00" -> "118000.00").
- Dates: copy exactly as printed (do not reformat).
- If a field is not on the document, return null. Never guess. Never fill a field from
  another field (e.g. do not compute a total that is not printed).
- If the document is not an invoice, set document_type accordingly and fill what you can.
- List in low_confidence_fields any field you could not read clearly.
"""
