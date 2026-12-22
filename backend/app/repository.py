"""Loads the plain-data snapshots the rules work on (MasterData, PriorInvoice) from the DB."""

from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from .models import Invoice, PurchaseOrder, Run, Vendor
from .rules.context import MasterData, PoLineRecord, PoRecord, PriorInvoice, VendorRecord


def load_master(session: Session) -> MasterData:
    balances = {
        row.po_line_id: (Decimal(row.open_qty), Decimal(row.open_value))
        for row in session.execute(text("SELECT po_line_id, open_qty, open_value FROM po_line_balances"))
    }
    vendors = [
        VendorRecord(
            id=v.id, code=v.vendor_code, legal_name=v.legal_name, aliases=tuple(v.aliases or ()), status=v.status,
            bank_account=v.bank_account_number, bank_ifsc=v.bank_ifsc, known_contact_phone=v.known_contact_phone,
            gstins=tuple(g.gstin for g in v.gstins),
        )
        for v in session.scalars(select(Vendor).options(selectinload(Vendor.gstins)))
    ]
    pos = []
    for po in session.scalars(select(PurchaseOrder).options(selectinload(PurchaseOrder.lines))):
        lines = tuple(
            PoLineRecord(
                id=pl.id, line_no=pl.line_no, item_code=pl.item_code, description=pl.description,
                billing_basis=pl.billing_basis, quantity=pl.quantity, uom=pl.uom, unit_price=pl.unit_price,
                gst_rate=pl.gst_rate, line_value=pl.line_value,
                open_qty=balances.get(pl.id, (pl.quantity, pl.line_value))[0],
                open_value=balances.get(pl.id, (pl.quantity, pl.line_value))[1],
            )
            for pl in po.lines
        )
        pos.append(PoRecord(
            id=po.id, po_number=po.po_number, vendor_id=po.vendor_id, status=po.status, is_recurring=po.is_recurring,
            currency=po.currency, buyer_name=po.buyer_name, lines=lines,
        ))
    return MasterData(vendors, pos)


def load_priors(session: Session, exclude_run_id: int) -> list[PriorInvoice]:
    rows = session.execute(
        select(Run.id, Run.file_hash, Run.final_outcome, Invoice.vendor_id, Invoice.invoice_number_norm,
               Invoice.total, Invoice.invoice_date, Invoice.po_id, Invoice.service_period, Invoice.invoice_number_raw)
        .outerjoin(Invoice, Invoice.run_id == Run.id)
        .where(Run.id != exclude_run_id)
        .order_by(Run.id)
    ).all()
    return [
        PriorInvoice(run_id=r.id, vendor_id=r.vendor_id, invoice_number_norm=r.invoice_number_norm, total=r.total,
                     invoice_date=r.invoice_date, po_id=r.po_id, final_outcome=r.final_outcome, file_hash=r.file_hash,
                     service_period=r.service_period, invoice_number_raw=r.invoice_number_raw)
        for r in rows
    ]
