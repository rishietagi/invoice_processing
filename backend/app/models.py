"""Database tables. See DATA_MODEL.md for the reasoning behind each one.

Conventions:
  * Money is NUMERIC(14,2) and quantities NUMERIC(14,3). Never float (D-025).
  * Small fixed vocabularies (status, verdict, ...) are text + CHECK constraints,
    which keeps them readable in SQL and easy to extend.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

MONEY = Numeric(14, 2)
QTY = Numeric(14, 3)


def one_of(table: str, column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=f"ck_{table}_{column}")


def created_at_column() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# --------------------------------------------------------------------------- #
# Master data (seeded from data/*.csv)
# --------------------------------------------------------------------------- #

VENDOR_STATUSES = ("active", "inactive", "blocked")


class Vendor(Base):
    __tablename__ = "vendors"
    __table_args__ = (one_of("vendors", "status", VENDOR_STATUSES),)

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_code: Mapped[str] = mapped_column(Text, unique=True)
    legal_name: Mapped[str] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    status: Mapped[str] = mapped_column(Text, server_default="active")
    bank_account_number: Mapped[str | None] = mapped_column(Text)
    bank_ifsc: Mapped[str | None] = mapped_column(Text)
    known_contact_phone: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()

    gstins: Mapped[list["VendorGstin"]] = relationship(back_populates="vendor")
    purchase_orders: Mapped[list["PurchaseOrder"]] = relationship(back_populates="vendor")


class VendorGstin(Base):
    __tablename__ = "vendor_gstins"

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    gstin: Mapped[str] = mapped_column(Text, unique=True)
    state_code: Mapped[str] = mapped_column(Text)

    vendor: Mapped[Vendor] = relationship(back_populates="gstins")


PO_STATUSES = ("open", "closed", "cancelled")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (one_of("purchase_orders", "status", PO_STATUSES),)

    id: Mapped[int] = mapped_column(primary_key=True)
    po_number: Mapped[str] = mapped_column(Text, unique=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    status: Mapped[str] = mapped_column(Text, server_default="open")
    is_recurring: Mapped[bool] = mapped_column(Boolean, server_default="false")
    currency: Mapped[str] = mapped_column(Text, server_default="INR")
    po_date: Mapped[date] = mapped_column(Date)
    buyer_name: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()

    vendor: Mapped[Vendor] = relationship(back_populates="purchase_orders")
    lines: Mapped[list["PoLine"]] = relationship(
        back_populates="purchase_order", order_by="PoLine.line_no"
    )


BILLING_BASES = ("quantity", "value")


class PoLine(Base):
    __tablename__ = "po_lines"
    __table_args__ = (
        UniqueConstraint("po_id", "line_no", name="uq_po_lines_po_line"),
        one_of("po_lines", "billing_basis", BILLING_BASES),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    item_code: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    billing_basis: Mapped[str] = mapped_column(Text, server_default="quantity")
    quantity: Mapped[Decimal] = mapped_column(QTY)
    uom: Mapped[str] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(MONEY)  # net of GST
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    line_value: Mapped[Decimal] = mapped_column(MONEY)  # quantity x unit_price

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="lines")


# --------------------------------------------------------------------------- #
# Run records (one set per invoice processed)
# --------------------------------------------------------------------------- #

RUN_STATUSES = ("pending", "running", "completed")
VERDICTS = ("approve", "hold", "reject")
FINAL_OUTCOMES = ("approved", "rejected", "pending_review")


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (
        one_of("runs", "status", RUN_STATUSES),
        one_of("runs", "system_verdict", VERDICTS),
        one_of("runs", "final_outcome", FINAL_OUTCOMES),
        one_of("runs", "explanation_source", ("llm", "template")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)  # displayed as RUN-0001
    created_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    file_name: Mapped[str] = mapped_column(Text)
    file_hash: Mapped[str] = mapped_column(Text, index=True)  # SHA-256
    file_bytes: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)  # original PDF
    file_size: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(Integer)
    is_scanned: Mapped[bool | None] = mapped_column(Boolean)

    # Written once by the decision engine, never changed (D-023; enforced by trigger).
    system_verdict: Mapped[str | None] = mapped_column(Text)
    # Changes only through review_actions.
    final_outcome: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    explanation: Mapped[str | None] = mapped_column(Text)
    explanation_source: Mapped[str | None] = mapped_column(Text)
    next_action: Mapped[str | None] = mapped_column(Text)
    related_run_id: Mapped[int | None] = mapped_column(ForeignKey("runs.id"))
    model_used: Mapped[str | None] = mapped_column(Text)

    invoice: Mapped["Invoice | None"] = relationship(back_populates="run", uselist=False)
    stages: Mapped[list["StageResult"]] = relationship(
        back_populates="run", order_by="StageResult.seq"
    )
    rules: Mapped[list["RuleResult"]] = relationship(back_populates="run", order_by="RuleResult.id")
    reviews: Mapped[list["ReviewAction"]] = relationship(
        back_populates="run", order_by="ReviewAction.id"
    )

    @property
    def display_id(self) -> str:
        return f"RUN-{self.id:04d}"


class Invoice(Base):
    """What was read from the PDF: key fields as columns (searchable by rules),
    the full extraction as JSONB (D-022)."""

    __tablename__ = "invoices"
    __table_args__ = (
        one_of("invoices", "document_type", ("invoice", "credit_note", "other")),
        one_of("invoices", "vendor_match_method", ("gstin", "name", "alias", "none")),
        one_of(
            "invoices", "po_match_method", ("explicit", "suggested", "reviewer_confirmed", "none")
        ),
        # DB backstop against paying twice (D-025): even buggy code cannot store
        # a second APPROVED invoice with the same vendor + normalised number.
        Index(
            "uq_invoices_vendor_number_approved",
            "vendor_id",
            "invoice_number_norm",
            unique=True,
            postgresql_where=text("is_approved"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), unique=True)
    document_type: Mapped[str | None] = mapped_column(Text)

    vendor_name_raw: Mapped[str | None] = mapped_column(Text)
    vendor_gstin_raw: Mapped[str | None] = mapped_column(Text)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"), index=True)
    vendor_match_method: Mapped[str | None] = mapped_column(Text)

    invoice_number_raw: Mapped[str | None] = mapped_column(Text)
    invoice_number_norm: Mapped[str | None] = mapped_column(Text, index=True)
    invoice_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)

    po_reference_raw: Mapped[str | None] = mapped_column(Text)
    po_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    po_match_method: Mapped[str | None] = mapped_column(Text)

    currency: Mapped[str | None] = mapped_column(Text)
    subtotal: Mapped[Decimal | None] = mapped_column(MONEY)
    cgst: Mapped[Decimal | None] = mapped_column(MONEY)
    sgst: Mapped[Decimal | None] = mapped_column(MONEY)
    igst: Mapped[Decimal | None] = mapped_column(MONEY)
    tax_total: Mapped[Decimal | None] = mapped_column(MONEY)
    total: Mapped[Decimal | None] = mapped_column(MONEY)

    bank_account_raw: Mapped[str | None] = mapped_column(Text)
    bank_ifsc_raw: Mapped[str | None] = mapped_column(Text)
    service_period: Mapped[str | None] = mapped_column(Text)

    is_approved: Mapped[bool] = mapped_column(Boolean, server_default="false")
    extraction: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")

    run: Mapped[Run] = relationship(back_populates="invoice")


STAGE_STATUSES = ("pending", "running", "passed", "flagged", "failed", "skipped")


class StageResult(Base):
    """One row per stage per run. Written BEFORE it is streamed, so the live
    view can replay after a refresh (D-017)."""

    __tablename__ = "stage_results"
    __table_args__ = (
        UniqueConstraint("run_id", "stage_code", name="uq_stage_results_run_stage"),
        one_of("stage_results", "status", STAGE_STATUSES),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    stage_code: Mapped[str] = mapped_column(Text)  # S0 ... S10
    stage_name: Mapped[str] = mapped_column(Text)
    seq: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    summary: Mapped[str | None] = mapped_column(Text)
    skip_reason: Mapped[str | None] = mapped_column(Text)
    output: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")

    run: Mapped[Run] = relationship(back_populates="stages")


RULE_OUTCOMES = ("pass", "info", "hold", "reject", "skipped")


class RuleResult(Base):
    """The audit trail: every rule evaluated, with the evidence it used."""

    __tablename__ = "rule_results"
    __table_args__ = (one_of("rule_results", "outcome", RULE_OUTCOMES),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    stage_code: Mapped[str] = mapped_column(Text)
    rule_code: Mapped[str] = mapped_column(Text, index=True)  # e.g. DUP-EXACT, TOL-PRICE
    outcome: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    # {expected, actual, threshold, variance, ...}
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = created_at_column()

    run: Mapped[Run] = relationship(back_populates="rules")


class LedgerEntry(Base):
    """Append-only PO draw-down (D-021). UPDATE/DELETE are blocked by a trigger."""

    __tablename__ = "ledger_entries"
    __table_args__ = (
        # The same invoice can never post to the same PO line twice.
        UniqueConstraint("run_id", "po_line_id", "entry_type", name="uq_ledger_run_line_type"),
        one_of("ledger_entries", "entry_type", ("invoice", "reversal")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    po_line_id: Mapped[int] = mapped_column(ForeignKey("po_lines.id"), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    entry_type: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(QTY)  # negative for reversals
    value: Mapped[Decimal] = mapped_column(MONEY)  # negative for reversals
    posted_by: Mapped[str] = mapped_column(Text)  # 'system' or reviewer name
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()


class ReviewAction(Base):
    """A human resolving a Hold (D-004) or confirming a suggested PO (D-014)."""

    __tablename__ = "review_actions"
    __table_args__ = (
        one_of("review_actions", "action", ("approve", "reject", "confirm_po")),
        CheckConstraint("length(trim(note)) > 0", name="ck_review_actions_note_required"),
        CheckConstraint(
            "length(trim(reviewer_name)) > 0", name="ck_review_actions_reviewer_required"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    action: Mapped[str] = mapped_column(Text)
    reviewer_name: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text)
    confirmed_po_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id"))
    created_at: Mapped[datetime] = created_at_column()

    run: Mapped[Run] = relationship(back_populates="reviews")


# --------------------------------------------------------------------------- #
# Extra DDL that SQLAlchemy's create_all does not cover
# --------------------------------------------------------------------------- #

EXTRA_DDL: list[str] = [
    # Open balance per PO line, always calculated from the ledger, never stored (D-021).
    """
    CREATE OR REPLACE VIEW po_line_balances AS
    SELECT l.id AS po_line_id,
           l.po_id,
           l.line_no,
           l.billing_basis,
           l.quantity                                   AS ordered_qty,
           l.line_value                                 AS ordered_value,
           COALESCE(SUM(e.quantity), 0)                 AS billed_qty,
           COALESCE(SUM(e.value), 0)                    AS billed_value,
           l.quantity   - COALESCE(SUM(e.quantity), 0)  AS open_qty,
           l.line_value - COALESCE(SUM(e.value), 0)     AS open_value
    FROM po_lines l
    LEFT JOIN ledger_entries e ON e.po_line_id = l.id
    GROUP BY l.id
    """,
    # The ledger is append-only: corrections are reversing rows, never edits (D-021).
    """
    CREATE OR REPLACE FUNCTION forbid_ledger_mutation() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION USING MESSAGE =
            'ledger_entries is append-only (post a reversal instead of ' || TG_OP || ')';
    END;
    $$ LANGUAGE plpgsql
    """,
    "DROP TRIGGER IF EXISTS ledger_append_only ON ledger_entries",
    """
    CREATE TRIGGER ledger_append_only
    BEFORE UPDATE OR DELETE ON ledger_entries
    FOR EACH ROW EXECUTE FUNCTION forbid_ledger_mutation()
    """,
    # The system verdict is written once and never changed (D-023).
    """
    CREATE OR REPLACE FUNCTION forbid_verdict_change() RETURNS trigger AS $$
    BEGIN
        IF OLD.system_verdict IS NOT NULL
           AND NEW.system_verdict IS DISTINCT FROM OLD.system_verdict THEN
            RAISE EXCEPTION 'runs.system_verdict is immutable once set';
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """,
    "DROP TRIGGER IF EXISTS runs_verdict_immutable ON runs",
    """
    CREATE TRIGGER runs_verdict_immutable
    BEFORE UPDATE ON runs
    FOR EACH ROW EXECUTE FUNCTION forbid_verdict_change()
    """,
]
