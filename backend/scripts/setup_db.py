"""Create the schema and load master data (vendors, GSTINs, POs, PO lines) from data/*.csv.

Usage (from backend/):
    python -m scripts.setup_db            # create missing tables; seed only if empty
    python -m scripts.setup_db --reset    # DROP EVERYTHING (including run history), recreate, reseed

Master data is validated on load: an invalid GSTIN check digit or IFSC format stops the seed,
because the rules engine later trusts this data as the source of truth.
"""

import argparse
import csv
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, text

from app.config import DATA_DIR
from app.db import Base, get_engine, new_session
from app.models import EXTRA_DDL, PoLine, PurchaseOrder, Vendor, VendorGstin
from app.validators import (
    gstin_state_code,
    is_valid_gstin,
    is_valid_ifsc,
    normalise_account_number,
    normalise_gstin,
    normalise_ifsc,
)


def read_csv(name: str) -> list[dict[str, str]]:
    with open(DATA_DIR / name, newline="", encoding="utf-8") as handle:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(handle)]


def create_schema(reset: bool) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        if reset:
            conn.exec_driver_sql("DROP VIEW IF EXISTS po_line_balances")
            Base.metadata.drop_all(conn)
        Base.metadata.create_all(conn)
        for ddl in EXTRA_DDL:
            conn.exec_driver_sql(ddl)


def seed_master_data() -> None:
    with new_session() as session:
        if session.scalar(select(func.count()).select_from(Vendor)):
            print("Master data already present; skipping seed (use --reset to reload).")
            return

        vendor_ids: dict[str, int] = {}
        for row in read_csv("vendors.csv"):
            ifsc = normalise_ifsc(row["bank_ifsc"])
            if not is_valid_ifsc(ifsc):
                raise ValueError(f"{row['vendor_code']}: invalid IFSC {row['bank_ifsc']!r}")
            vendor = Vendor(
                vendor_code=row["vendor_code"],
                legal_name=row["legal_name"],
                aliases=[a for a in row["aliases"].split("|") if a],
                status=row["status"],
                bank_account_number=normalise_account_number(row["bank_account_number"]),
                bank_ifsc=ifsc,
                known_contact_phone=row["known_contact_phone"],
            )
            session.add(vendor)
            session.flush()
            vendor_ids[vendor.vendor_code] = vendor.id

        for row in read_csv("vendor_gstins.csv"):
            gstin = normalise_gstin(row["gstin"])
            if not is_valid_gstin(gstin):
                raise ValueError(f"{row['vendor_code']}: invalid GSTIN {row['gstin']!r}")
            session.add(
                VendorGstin(
                    vendor_id=vendor_ids[row["vendor_code"]],
                    gstin=gstin,
                    state_code=gstin_state_code(gstin),
                )
            )

        po_ids: dict[str, int] = {}
        for row in read_csv("purchase_orders.csv"):
            po = PurchaseOrder(
                po_number=row["po_number"],
                vendor_id=vendor_ids[row["vendor_code"]],
                status=row["status"],
                is_recurring=row["is_recurring"].lower() == "true",
                currency=row["currency"],
                po_date=date.fromisoformat(row["po_date"]),
                buyer_name=row["buyer_name"] or None,
            )
            session.add(po)
            session.flush()
            po_ids[po.po_number] = po.id

        for row in read_csv("po_lines.csv"):
            quantity = Decimal(row["quantity"])
            unit_price = Decimal(row["unit_price"])
            session.add(
                PoLine(
                    po_id=po_ids[row["po_number"]],
                    line_no=int(row["line_no"]),
                    item_code=row["item_code"] or None,
                    description=row["description"],
                    billing_basis=row["billing_basis"],
                    quantity=quantity,
                    uom=row["uom"],
                    unit_price=unit_price,
                    gst_rate=Decimal(row["gst_rate"]),
                    line_value=(quantity * unit_price).quantize(Decimal("0.01")),
                )
            )

        session.commit()


def print_summary() -> None:
    with new_session() as session:
        for table in ("vendors", "vendor_gstins", "purchase_orders", "po_lines", "runs"):
            count = session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
            print(f"  {table:<16} {count}")
        rows = session.execute(
            text(
                "SELECT po.po_number, b.line_no, b.ordered_qty, b.open_qty, b.open_value "
                "FROM po_line_balances b JOIN purchase_orders po ON po.id = b.po_id "
                "ORDER BY po.po_number, b.line_no"
            )
        ).all()
        print("\n  Open PO balances (from the ledger view):")
        for po_number, line_no, ordered, open_qty, open_value in rows:
            print(f"  {po_number} L{line_no}: ordered {ordered}, open {open_qty}, open value ₹{open_value:,}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="drop all tables (incl. run history) first")
    args = parser.parse_args()

    create_schema(reset=args.reset)
    seed_master_data()
    print("Database ready:")
    print_summary()


if __name__ == "__main__":
    main()
