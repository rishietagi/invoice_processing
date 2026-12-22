"""Human resolution of a held invoice (D-004, D-014). The system's verdict is never changed (D-023);
the reviewer's decision becomes the FINAL OUTCOME, with a mandatory note, in the audit trail.

  approve     -> the same locked ledger re-check + posting the pipeline uses: a person cannot approve
                 past the PO balance either. Needs a PO (for a no-PO invoice, confirm one first).
  reject      -> final outcome rejected; nothing posted.
  confirm_po  -> the reviewer names the PO for an invoice that had none (EC-D). Every check is re-run
                 against it; if all pass, the invoice is approved and posted; otherwise it stays on
                 hold and the new reasons are shown.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .db import new_session
from .extraction.pdf_reader import read_pdf
from .extraction.schema import InvoiceExtraction
from .ledger import BalanceChanged, post_ledger
from .models import Invoice, ReviewAction, RuleResult as RuleRow, Run
from .repository import load_master, load_priors
from .rules.engine import evaluate
from .rules.s3_validate import normalise
from .rules.s6_po import lookup_po
from .rules.s7_reconcile import match_lines
from .rules.parsing import normalise_doc_number

REVIEW_STAGE = "RV"


class ReviewError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@dataclass
class ReviewResult:
    final_outcome: str
    message: str
    recheck: list[dict]


def review(run_id: int, action: str, reviewer: str, note: str, po_number: str | None = None) -> ReviewResult:
    reviewer, note = (reviewer or "").strip(), (note or "").strip()
    if action not in ("approve", "reject", "confirm_po"):
        raise ReviewError(400, "Action must be approve, reject or confirm_po.")
    if not reviewer or not note:
        raise ReviewError(400, "Your name and a note are required: they go into the audit trail.")

    with new_session() as session:
        run = session.get(Run, run_id)
        if run is None:
            raise ReviewError(404, f"Run {run_id} not found.")
        if run.status != "completed" or run.final_outcome != "pending_review":
            raise ReviewError(409, f"{run.display_id} is not waiting for review (outcome: {run.final_outcome}).")
        invoice = session.scalar(select(Invoice).where(Invoice.run_id == run_id))

        if action == "reject":
            _record(session, run, "reject", reviewer, note, None)
            run.final_outcome, run.resolved_at = "rejected", datetime.now(UTC)
            run.next_action = f"Rejected by {reviewer}. Return the invoice to the vendor."
            session.commit()
            return ReviewResult("rejected", f"Rejected by {reviewer}.", [])

        if invoice is None or not invoice.extraction.get("data"):
            raise ReviewError(409, "Nothing was extracted from this invoice; it cannot be approved. Reject it or re-upload a readable copy.")
        extraction = InvoiceExtraction.model_validate(invoice.extraction["data"])
        master = load_master(session)

        if action == "confirm_po":
            po = lookup_po(normalise_doc_number(po_number), master)
            if po is None:
                raise ReviewError(400, f"PO '{po_number}' does not exist.")
            # Re-run every check as if the vendor had quoted this PO.
            pdf = session.scalar(select(Run.file_bytes).where(Run.id == run_id))
            read = read_pdf(pdf)
            ev = evaluate(extraction.model_copy(update={"po_reference": po.po_number}), read.text, read.is_scanned,
                          master, load_priors(session, run_id), date.today())
            recheck = [r for s in ev.stages for r in s.rules] + (ev.decision.report.rules if ev.decision.report else [])
            for r in recheck:
                session.add(RuleRow(run_id=run_id, stage_code=REVIEW_STAGE, rule_code=r.code, outcome=r.outcome,
                                    message=f"[Re-check against {po.po_number}] {r.message}", evidence=r.evidence))
            invoice.po_id, invoice.po_match_method = po.id, "reviewer_confirmed"
            _record(session, run, "confirm_po", reviewer, note, po.id)
            summary = [{"code": r.code, "outcome": r.outcome, "message": r.message} for r in recheck if r.outcome in ("hold", "reject")]
            if ev.decision.verdict != "approve":
                run.next_action = f"{po.po_number} confirmed by {reviewer}, but the re-check found: " + \
                    ", ".join(dict.fromkeys(r["code"] for r in summary)) + ". " + (ev.decision.next_action or "")
                session.commit()
                return ReviewResult("pending_review", f"{po.po_number} confirmed; still on hold after the re-check.", summary)
            return _approve(session, run, ev.invoice, po, reviewer,
                            f"{po.po_number} confirmed by {reviewer} and all checks passed against it.", posted_by=reviewer)

        # approve
        if invoice.po_id is None:
            raise ReviewError(409, "This invoice has no PO. Confirm the PO first, so it can be checked against it.")
        po = next(p for p in master.pos if p.id == invoice.po_id)
        _record(session, run, "approve", reviewer, note, None)
        return _approve(session, run, normalise(extraction), po, reviewer, f"Approved by {reviewer}.", posted_by=reviewer)


def _approve(session, run, inv, po, reviewer, message, posted_by) -> ReviewResult:
    matches = match_lines(inv, po) if inv.lines else []
    if any(m.po_line is None for m in matches):
        session.rollback()
        raise ReviewError(409, "Some invoice lines do not match the PO, so they cannot be posted. Reject the invoice or amend the PO.")
    try:
        posted = post_ledger(session, run.id, po, matches, f"{run.display_id} approved by {reviewer}", posted_by=posted_by)
    except BalanceChanged as exc:
        session.rollback()
        raise ReviewError(409, f"Cannot approve: {exc} Raise a PO amendment first.") from exc
    except IntegrityError as exc:
        session.rollback()
        raise ReviewError(409, "Cannot approve: an invoice with the same vendor and number is already approved.") from exc
    run.final_outcome, run.resolved_at = "approved", datetime.now(UTC)
    run.next_action = f"Approved by {reviewer}. Release for payment on the due date."
    session.commit()
    return _approved_result(message, posted)


def _approved_result(message: str, posted: list[str]) -> ReviewResult:
    return ReviewResult("approved", message + (" Posted: " + "; ".join(posted) + "." if posted else ""), [])


def _record(session, run, action, reviewer, note, po_id) -> None:
    session.add(ReviewAction(run_id=run.id, action=action, reviewer_name=reviewer, note=note, confirmed_po_id=po_id))
