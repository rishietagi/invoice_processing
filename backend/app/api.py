"""HTTP API: upload, live stream (SSE), run history, run detail, original PDF.

Money is always returned as an exact decimal STRING (never a float), via jsonable().
"""

import hashlib
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import defer

from .config import get_settings
from .db import new_session
from .review import ReviewError, review
from .models import Invoice, LedgerEntry, PoLine, PurchaseOrder, ReviewAction, RuleResult, Run, StageResult, Vendor
from .pipeline import run_summary, stage_dict, stream_run
from .policy import get_policy
from .rules.results import jsonable

router = APIRouter()


@router.post("/runs", status_code=201)
def create_run(file: UploadFile) -> dict:
    """Store the uploaded PDF and create a pending run. Processing starts when the stream is opened."""
    data = file.file.read()
    limits = get_policy().limits
    if not data:
        raise HTTPException(400, "The file is empty.")
    if len(data) > limits.max_upload_bytes:
        raise HTTPException(413, f"The file is larger than {limits.max_upload_mb} MB.")
    run = Run(file_name=file.filename or "invoice.pdf", file_hash=hashlib.sha256(data).hexdigest(),
              file_bytes=data, file_size=len(data))
    with new_session() as session:
        session.add(run)
        session.commit()
        return {"id": run.id, "display_id": run.display_id, "events_url": f"/runs/{run.id}/events"}


def _samples() -> tuple[Path, list[dict]]:
    folder = Path(get_settings().samples_dir)
    manifest = folder / "manifest.json"
    return folder, (json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else [])


@router.get("/samples")
def list_samples() -> dict:
    """Demo invoices for the sample picker, each with the scenario it demonstrates."""
    return {"items": _samples()[1]}


@router.get("/samples/{file_name}")
def download_sample(file_name: str) -> Response:
    """Download a prepared invoice PDF. Only files listed in the manifest are served (no path traversal)."""
    folder, manifest = _samples()
    if file_name not in {s["file"] for s in manifest}:
        raise HTTPException(404, f"No sample called {file_name}.")
    return Response((folder / file_name).read_bytes(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{file_name}"'})


@router.post("/samples/{file_name}/runs", status_code=201)
def run_sample(file_name: str) -> dict:
    folder, manifest = _samples()
    if file_name not in {s["file"] for s in manifest}:
        raise HTTPException(404, f"No sample called {file_name}.")
    data = (folder / file_name).read_bytes()
    run = Run(file_name=file_name, file_hash=hashlib.sha256(data).hexdigest(), file_bytes=data, file_size=len(data))
    with new_session() as session:
        session.add(run)
        session.commit()
        return {"id": run.id, "display_id": run.display_id, "events_url": f"/runs/{run.id}/events"}


class ReviewIn(BaseModel):
    action: str  # approve | reject | confirm_po
    reviewer: str
    note: str
    po_number: str | None = None


@router.post("/runs/{run_id}/review")
def review_run(run_id: int, body: ReviewIn) -> dict:
    try:
        result = review(run_id, body.action, body.reviewer, body.note, body.po_number)
    except ReviewError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    return {"final_outcome": result.final_outcome, "message": result.message, "recheck": result.recheck}


@router.get("/stats")
def stats() -> dict:
    """Dashboard figures: count and value by outcome, and the most common reasons invoices stop."""
    with new_session() as session:
        rows = session.execute(
            select(Run.final_outcome, func.count(Run.id), func.coalesce(func.sum(Invoice.total), 0))
            .outerjoin(Invoice, Invoice.run_id == Run.id)
            .where(Run.status == "completed").group_by(Run.final_outcome)
        ).all()
        by_outcome = {o: {"count": c, "value": jsonable(v)} for o, c, v in rows if o}
        reasons = session.execute(
            select(RuleResult.rule_code, func.count(func.distinct(RuleResult.run_id)))
            .where(RuleResult.outcome.in_(("hold", "reject")), RuleResult.stage_code != "RV")
            .group_by(RuleResult.rule_code).order_by(func.count(func.distinct(RuleResult.run_id)).desc()).limit(6)
        ).all()
        overrides = session.scalar(
            select(func.count(Run.id)).where(Run.system_verdict == "hold", Run.final_outcome == "approved"))
    return {"by_outcome": by_outcome, "top_reasons": [{"code": c, "runs": n} for c, n in reasons],
            "holds_released_by_reviewers": overrides}


@router.get("/pos")
def list_pos() -> dict:
    """Purchase orders with their live balances: ordered, billed (from the append-only ledger), open,
    and which invoice runs drew each line down."""
    from sqlalchemy import text as sql_text
    from sqlalchemy.orm import selectinload

    with new_session() as session:
        balances = {r.po_line_id: r for r in session.execute(sql_text(
            "SELECT po_line_id, billed_qty, billed_value, open_qty, open_value FROM po_line_balances"))}
        drawdowns: dict[int, list[dict]] = {}
        for entry in session.scalars(select(LedgerEntry).order_by(LedgerEntry.id)):
            drawdowns.setdefault(entry.po_line_id, []).append(
                {"run_id": entry.run_id, "display_id": f"RUN-{entry.run_id:04d}", "quantity": entry.quantity,
                 "value": entry.value, "posted_by": entry.posted_by})
        pos = session.scalars(select(PurchaseOrder).options(selectinload(PurchaseOrder.lines))
                              .order_by(PurchaseOrder.po_number)).all()
        vendors = {v.id: v for v in session.scalars(select(Vendor))}
        items = []
        for po in pos:
            lines = []
            for pl in po.lines:
                b = balances.get(pl.id)
                lines.append({
                    "line_no": pl.line_no, "item_code": pl.item_code, "description": pl.description,
                    "billing_basis": pl.billing_basis, "uom": pl.uom, "unit_price": pl.unit_price, "gst_rate": pl.gst_rate,
                    "ordered_qty": pl.quantity, "ordered_value": pl.line_value,
                    "billed_qty": b.billed_qty if b else 0, "billed_value": b.billed_value if b else 0,
                    "open_qty": b.open_qty if b else pl.quantity, "open_value": b.open_value if b else pl.line_value,
                    "drawdowns": drawdowns.get(pl.id, []),
                })
            vendor = vendors.get(po.vendor_id)
            items.append(jsonable({
                "po_number": po.po_number, "status": po.status, "is_recurring": po.is_recurring,
                "po_date": po.po_date, "buyer": po.buyer_name, "currency": po.currency,
                "vendor": {"code": vendor.vendor_code, "name": vendor.legal_name, "status": vendor.status} if vendor else None,
                "ordered_value": sum((l["ordered_value"] for l in lines), 0),
                "billed_value": sum((l["billed_value"] for l in lines), 0),
                "lines": lines,
            }))
        return {"items": items}


@router.get("/runs/{run_id}/events")
def run_events(run_id: int) -> StreamingResponse:
    """Server-sent events: executes the run (or replays / tails it) and streams each saved stage."""
    return StreamingResponse(
        stream_run(run_id), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@router.get("/runs")
def list_runs(
    outcome: str | None = Query(None, description="approved | rejected | pending_review"),
    verdict: str | None = Query(None, description="approve | hold | reject"),
    q: str | None = Query(None, description="search vendor, invoice number, file name or RUN id"),
    limit: int = Query(100, le=500),
) -> dict:
    with new_session() as session:
        stmt = (
            select(Run, Invoice, Vendor, PurchaseOrder)
            .options(defer(Run.file_bytes))
            .outerjoin(Invoice, Invoice.run_id == Run.id)
            .outerjoin(Vendor, Vendor.id == Invoice.vendor_id)
            .outerjoin(PurchaseOrder, PurchaseOrder.id == Invoice.po_id)
            .order_by(Run.id.desc())
            .limit(limit)
        )
        if outcome:
            stmt = stmt.where(Run.final_outcome == outcome)
        if verdict:
            stmt = stmt.where(Run.system_verdict == verdict)
        if q:
            like = f"%{q.strip()}%"
            run_number = q.upper().removeprefix("RUN-").lstrip("0")
            conditions = [Vendor.legal_name.ilike(like), Invoice.vendor_name_raw.ilike(like),
                          Invoice.invoice_number_raw.ilike(like), Run.file_name.ilike(like)]
            if run_number.isdigit():
                conditions.append(Run.id == int(run_number))
            stmt = stmt.where(or_(*conditions))
        rows = session.execute(stmt).all()

        run_ids = [r.Run.id for r in rows]
        reasons: dict[int, list[str]] = {}
        for rule in session.scalars(select(RuleResult).where(RuleResult.run_id.in_(run_ids),
                                                             RuleResult.outcome.in_(("hold", "reject")))):
            codes = reasons.setdefault(rule.run_id, [])
            if rule.rule_code not in codes:
                codes.append(rule.rule_code)

        items = []
        for run, invoice, vendor, po in rows:
            duration = (run.finished_at - run.started_at).total_seconds() if run.finished_at and run.started_at else None
            items.append({
                **run_summary(run),
                "vendor_name": vendor.legal_name if vendor else (invoice.vendor_name_raw if invoice else None),
                "invoice_number": invoice.invoice_number_raw if invoice else None,
                "total": jsonable(invoice.total) if invoice else None,
                "po_number": po.po_number if po else (invoice.po_reference_raw if invoice else None),
                "reasons": reasons.get(run.id, []),
                "duration_s": round(duration, 1) if duration is not None else None,
            })
        return {"items": items, "count": len(items)}


@router.get("/runs/{run_id}")
def get_run(run_id: int) -> dict:
    with new_session() as session:
        run = session.get(Run, run_id, options=[defer(Run.file_bytes)])
        if run is None:
            raise HTTPException(404, f"Run {run_id} not found")
        invoice = session.scalar(select(Invoice).where(Invoice.run_id == run_id))
        stages = session.scalars(select(StageResult).where(StageResult.run_id == run_id).order_by(StageResult.seq)).all()
        rules = session.scalars(select(RuleResult).where(RuleResult.run_id == run_id).order_by(RuleResult.id)).all()
        reviews = session.scalars(select(ReviewAction).where(ReviewAction.run_id == run_id).order_by(ReviewAction.id)).all()
        ledger = session.execute(
            select(LedgerEntry, PoLine, PurchaseOrder).join(PoLine, PoLine.id == LedgerEntry.po_line_id)
            .join(PurchaseOrder, PurchaseOrder.id == PoLine.po_id).where(LedgerEntry.run_id == run_id)
            .order_by(LedgerEntry.id)
        ).all()
        vendor = session.get(Vendor, invoice.vendor_id) if invoice and invoice.vendor_id else None
        po = session.get(PurchaseOrder, invoice.po_id) if invoice and invoice.po_id else None

        return {
            "run": {**run_summary(run), "file_size": run.file_size, "page_count": run.page_count,
                    "is_scanned": run.is_scanned, "related_run_id": run.related_run_id},
            "invoice": None if invoice is None else jsonable({
                "document_type": invoice.document_type,
                "vendor": {"code": vendor.vendor_code, "name": vendor.legal_name} if vendor else None,
                "vendor_name_raw": invoice.vendor_name_raw, "vendor_gstin": invoice.vendor_gstin_raw,
                "vendor_match_method": invoice.vendor_match_method,
                "invoice_number": invoice.invoice_number_raw, "invoice_number_norm": invoice.invoice_number_norm,
                "invoice_date": invoice.invoice_date, "due_date": invoice.due_date,
                "po_number": po.po_number if po else None, "po_reference_raw": invoice.po_reference_raw,
                "po_match_method": invoice.po_match_method, "currency": invoice.currency,
                "subtotal": invoice.subtotal, "cgst": invoice.cgst, "sgst": invoice.sgst, "igst": invoice.igst,
                "tax_total": invoice.tax_total, "total": invoice.total,
                "bank_account_masked": _mask(invoice.bank_account_raw), "bank_ifsc": invoice.bank_ifsc_raw,
                "line_items": (invoice.extraction or {}).get("data", {}).get("line_items", []),
                "is_approved": invoice.is_approved,
            }),
            "stages": [stage_dict(s, rules) for s in stages],
            "reviews": [{"action": r.action, "reviewer": r.reviewer_name, "note": r.note, "at": r.created_at,
                         "po_number": session.get(PurchaseOrder, r.confirmed_po_id).po_number if r.confirmed_po_id else None}
                        for r in reviews],
            "review_checks": [{"code": r.rule_code, "outcome": r.outcome, "message": r.message, "evidence": r.evidence}
                              for r in rules if r.stage_code == "RV"],
            "ledger": [jsonable({"po_number": p.po_number, "po_line": pl.line_no, "description": pl.description,
                                 "quantity": e.quantity, "value": e.value, "type": e.entry_type,
                                 "posted_by": e.posted_by, "at": e.created_at}) for e, pl, p in ledger],
        }


@router.get("/runs/{run_id}/file")
def get_run_file(run_id: int) -> Response:
    with new_session() as session:
        run = session.get(Run, run_id)
        if run is None:
            raise HTTPException(404, f"Run {run_id} not found")
        return Response(run.file_bytes, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{run.file_name}"'})


@router.get("/runs/{run_id}/preview.png")
def get_run_preview(run_id: int) -> Response:
    """First page of the invoice as a PNG, so the UI can show it as a clean sheet (no browser PDF chrome)."""
    import io

    import pdfplumber

    with new_session() as session:
        run = session.get(Run, run_id)
        if run is None:
            raise HTTPException(404, f"Run {run_id} not found")
        data = run.file_bytes
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            image = pdf.pages[0].to_image(resolution=110).original
        out = io.BytesIO()
        image.convert("RGB").save(out, "PNG", optimize=True)
    except Exception as exc:
        raise HTTPException(422, "This file cannot be previewed.") from exc
    # Never cache: run ids restart after a database reset, so a cached preview could show another invoice.
    return Response(out.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


def _mask(account: str | None) -> str | None:
    """Show only the last 4 digits of a bank account (D-013)."""
    if not account:
        return None
    digits = account.replace(" ", "")
    return "•" * max(len(digits) - 4, 0) + digits[-4:]
