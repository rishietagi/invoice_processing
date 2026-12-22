"""Plain data snapshots the rules work on.

Rules never touch the database or the AI: the pipeline loads these snapshots first, so every
rule is a pure function that can be tested with hand-built data.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


# ---- master data -----------------------------------------------------------

@dataclass(frozen=True)
class VendorRecord:
    id: int
    code: str
    legal_name: str
    aliases: tuple[str, ...]
    status: str
    bank_account: str | None
    bank_ifsc: str | None
    known_contact_phone: str | None
    gstins: tuple[str, ...]


@dataclass(frozen=True)
class PoLineRecord:
    id: int
    line_no: int
    item_code: str | None
    description: str
    billing_basis: str  # quantity | value
    quantity: Decimal
    uom: str
    unit_price: Decimal
    gst_rate: Decimal
    line_value: Decimal
    open_qty: Decimal  # from the ledger view, never stored
    open_value: Decimal


@dataclass(frozen=True)
class PoRecord:
    id: int
    po_number: str
    vendor_id: int
    status: str
    is_recurring: bool
    currency: str
    buyer_name: str | None
    lines: tuple[PoLineRecord, ...]


@dataclass
class MasterData:
    vendors: list[VendorRecord]
    pos: list[PoRecord]

    def vendor(self, vendor_id: int) -> VendorRecord | None:
        return next((v for v in self.vendors if v.id == vendor_id), None)


# ---- history (for duplicate checks) ---------------------------------------------

@dataclass(frozen=True)
class PriorInvoice:
    run_id: int
    vendor_id: int | None
    invoice_number_norm: str | None
    total: Decimal | None
    invoice_date: date | None
    po_id: int | None
    final_outcome: str | None  # approved | rejected | pending_review | None (incomplete run)
    file_hash: str
    service_period: str | None = None  # for recurring POs (DUP-PERIOD)
    invoice_number_raw: str | None = None

    @property
    def display_id(self) -> str:
        return f"RUN-{self.run_id:04d}"


# ---- the invoice, after deterministic normalisation (S3) -------------------------

@dataclass
class NormLine:
    index: int  # 1-based, as printed
    description: str | None
    item_code: str | None
    quantity: Decimal | None
    uom: str | None
    unit_price: Decimal | None
    amount: Decimal | None
    gst_rate: Decimal | None


@dataclass
class NormInvoice:
    document_type: str
    vendor_name: str | None
    vendor_gstin: str | None
    buyer_gstin: str | None
    invoice_number_raw: str | None
    invoice_number_norm: str | None
    invoice_date: date | None
    due_date: date | None
    po_reference_raw: str | None
    po_reference_norm: str | None
    currency: str | None
    amounts_include_tax: bool | None
    subtotal: Decimal | None
    cgst: Decimal | None
    sgst: Decimal | None
    igst: Decimal | None
    tax_total: Decimal | None
    total: Decimal | None
    bank_account: str | None
    bank_ifsc: str | None
    service_period: str | None
    lines: list[NormLine] = field(default_factory=list)
