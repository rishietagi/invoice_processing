"""Posting to the append-only PO ledger (D-021), shared by the pipeline (S8) and human review.

Always: lock the PO lines (SELECT ... FOR UPDATE), re-check the open balance UNDER the lock,
post, mark the invoice approved. The partial unique index on approved invoices fires at flush
if a twin was approved concurrently (D-025). The caller owns the transaction (commit/rollback).
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .formatting import qty, rupees
from .models import Invoice, LedgerEntry, PoLine
from .rules.context import PoRecord
from .rules.s7_reconcile import LineMatch


class BalanceChanged(Exception):
    """The open balance no longer covers this invoice."""


def post_ledger(session: Session, run_id: int, po: PoRecord, matches: list[LineMatch], note: str,
                posted_by: str = "system") -> list[str]:
    matched = [m for m in matches if m.po_line is not None]
    line_ids = sorted({m.po_line.id for m in matched})
    session.execute(select(PoLine.id).where(PoLine.id.in_(line_ids)).order_by(PoLine.id).with_for_update())
    billed = dict(session.execute(
        select(LedgerEntry.po_line_id, func.coalesce(func.sum(LedgerEntry.quantity), 0))
        .where(LedgerEntry.po_line_id.in_(line_ids)).group_by(LedgerEntry.po_line_id)
    ).all())
    wanted: dict[int, Decimal] = {}
    for m in matched:
        wanted[m.po_line.id] = wanted.get(m.po_line.id, Decimal("0")) + (m.line.quantity or Decimal("0"))
    for m in matched:
        pl = m.po_line
        if pl.billing_basis == "quantity":
            open_now = pl.quantity - Decimal(billed.get(pl.id, 0))
            if wanted[pl.id] > open_now:
                raise BalanceChanged(
                    f"{po.po_number} line {pl.line_no}: only {qty(open_now)} {pl.uom} open now; "
                    f"this invoice bills {qty(wanted[pl.id])}.")
    posted = []
    for m in matched:
        session.add(LedgerEntry(po_line_id=m.po_line.id, run_id=run_id, entry_type="invoice",
                                quantity=m.line.quantity or Decimal("0"), value=m.line.amount or Decimal("0"),
                                posted_by=posted_by, note=note))
        posted.append(f"line {m.po_line.line_no}: {qty(m.line.quantity or 0)} {m.po_line.uom}, {rupees(m.line.amount or 0)}")
    invoice = session.scalar(select(Invoice).where(Invoice.run_id == run_id))
    invoice.is_approved = True
    session.flush()  # unique-index backstop fires here
    return posted
