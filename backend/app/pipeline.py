"""Runs one invoice through S0-S10, saving every stage BEFORE streaming it (D-017).

Serverless-friendly (D-020): there is no background worker. The pipeline runs inside the
live-update request. A run lock stops two streams executing the same run:
  * run already completed      -> replay the saved stages;
  * another stream is running   -> tail the saved stages as they appear;
  * pending, or lock expired    -> execute. A restarted run reuses the saved AI extraction,
                                   so a dropped connection never costs a second AI call.

Fail closed (D-005): any stage failure skips what can't run, and S8 can then only HOLD/REJECT.
"""

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import new_session
from .explain import Facts, explain
from .extraction.gemini_client import extract_invoice
from .extraction.pdf_reader import check_intake, read_pdf
from .extraction.schema import InvoiceExtraction
from .formatting import mask_account, rupees
from .ledger import BalanceChanged, post_ledger
from .models import Invoice, RuleResult as RuleRow, Run, StageResult
from .repository import load_master, load_priors
from .rules.context import NormInvoice, PoRecord
from .rules.results import RuleResult, StageReport
from .rules.s3_validate import validate
from .rules.s4_vendor import VendorMatch, check_vendor
from .rules.s5_duplicates import check_duplicates, check_file_duplicate
from .rules.s6_po import lookup_po, match_po
from .rules.s7_reconcile import LineMatch, match_lines, reconcile
from .rules.s8_decide import Decision, decide

STAGES = [
    ("S0", "Intake"), ("S1", "Read document"), ("S2", "Extract (AI)"), ("S3", "Validate extraction"),
    ("S4", "Vendor check"), ("S5", "Duplicate check"), ("S6", "PO match"), ("S7", "Reconcile vs PO"),
    ("S8", "Decide"), ("S9", "Explain (AI)"), ("S10", "Record"),
]
NAMES = dict(STAGES)
LOCK_SECONDS = 150
TAIL_POLL_SECONDS = 0.5


def now() -> datetime:
    return datetime.now(UTC)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


# ---------------------------------------------------------------------------------------
# Serialisation shared by the stream and the REST API
# ---------------------------------------------------------------------------------------

def _public_output(output: dict | None) -> dict | None:
    """The S2 output carries the AI's raw extraction, including the bank account printed on the invoice.
    The database keeps it (re-checks need it); anything sent to a browser shows only the last 4 digits (D-013)."""
    extraction = (output or {}).get("extraction")
    if not isinstance(extraction, dict) or not extraction.get("bank_account_number"):
        return output
    return {**output, "extraction": {**extraction, "bank_account_number": mask_account(str(extraction["bank_account_number"]))}}


def stage_dict(stage: StageResult, rules: list[RuleRow]) -> dict:
    return {
        "code": stage.stage_code, "name": stage.stage_name, "seq": stage.seq, "status": stage.status,
        "summary": stage.summary, "skip_reason": stage.skip_reason, "duration_ms": stage.duration_ms,
        "started_at": stage.started_at, "finished_at": stage.finished_at, "output": _public_output(stage.output),
        "rules": [{"code": r.rule_code, "outcome": r.outcome, "message": r.message, "evidence": r.evidence}
                  for r in rules if r.stage_code == stage.stage_code],
    }


def run_summary(run: Run) -> dict:
    return {
        "id": run.id, "display_id": run.display_id, "status": run.status, "file_name": run.file_name,
        "system_verdict": run.system_verdict, "final_outcome": run.final_outcome, "next_action": run.next_action,
        "explanation": run.explanation, "explanation_source": run.explanation_source, "model_used": run.model_used,
        "created_at": run.created_at, "started_at": run.started_at, "finished_at": run.finished_at,
    }


# ---------------------------------------------------------------------------------------
# Entry point: decide whether to execute, replay or tail
# ---------------------------------------------------------------------------------------

def stream_run(run_id: int) -> Iterator[str]:
    with new_session() as session:
        run = session.get(Run, run_id)
        if run is None:
            yield sse("error", {"message": f"Run {run_id} not found"})
            return
        if run.status == "completed":
            yield from _replay(session, run)
            return
        acquired = session.execute(
            update(Run)
            .where(Run.id == run_id, Run.status != "completed",
                   (Run.locked_until.is_(None)) | (Run.locked_until < func.now()))
            .values(locked_until=func.now() + timedelta(seconds=LOCK_SECONDS), status="running",
                    started_at=func.coalesce(Run.started_at, func.now()))
            .returning(Run.id)
        ).first()
        session.commit()
    if acquired:
        yield from Pipeline(run_id).execute()
    else:
        yield from _tail(run_id)


def _replay(session: Session, run: Run) -> Iterator[str]:
    stages = session.scalars(select(StageResult).where(StageResult.run_id == run.id).order_by(StageResult.seq)).all()
    rules = session.scalars(select(RuleRow).where(RuleRow.run_id == run.id).order_by(RuleRow.id)).all()
    yield sse("init", {"run": run_summary(run), "stages": [{"code": c, "name": n} for c, n in STAGES], "mode": "replay"})
    for stage in stages:
        yield sse("stage", stage_dict(stage, rules))
    yield sse("complete", {"run": run_summary(run)})


def _tail(run_id: int) -> Iterator[str]:
    """Another request is executing this run: stream its saved stages as they appear."""
    sent: dict[str, str] = {}
    deadline = time.monotonic() + LOCK_SECONDS + 30
    first = True
    while time.monotonic() < deadline:
        with new_session() as session:
            run = session.get(Run, run_id)
            if first:
                yield sse("init", {"run": run_summary(run), "stages": [{"code": c, "name": n} for c, n in STAGES], "mode": "tail"})
                first = False
            stages = session.scalars(select(StageResult).where(StageResult.run_id == run_id).order_by(StageResult.seq)).all()
            rules = session.scalars(select(RuleRow).where(RuleRow.run_id == run_id)).all()
            for stage in stages:
                if sent.get(stage.stage_code) != stage.status:
                    sent[stage.stage_code] = stage.status
                    yield sse("stage", stage_dict(stage, rules))
            if run.status == "completed":
                yield sse("complete", {"run": run_summary(run)})
                return
        time.sleep(TAIL_POLL_SECONDS)
    yield sse("error", {"message": "Timed out waiting for the run to finish; reopen to resume."})


# ---------------------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------------------

@dataclass
class Context:
    pdf_bytes: bytes = b""
    file_hash: str = ""
    text: str = ""
    is_scanned: bool = False
    extraction: InvoiceExtraction | None = None
    invoice: NormInvoice | None = None
    vendor: VendorMatch | None = None
    po: PoRecord | None = None
    matches: list[LineMatch] | None = None


class Pipeline:
    def __init__(self, run_id: int):
        self.run_id = run_id
        self.session = new_session()
        self.ctx = Context()
        self.early_rules: list[RuleResult] = []  # S0-S2 rules feed the decision
        self.reports: dict[str, StageReport] = {}
        # In-memory copies of what was saved, so streaming needs no extra DB round trips.
        self.stage_rows: dict[str, StageResult] = {}
        self.rule_rows: dict[str, list[RuleRow]] = {}

    # ---- persistence helpers --------------------------------------------------------

    @property
    def run(self) -> Run:
        return self.session.get(Run, self.run_id)  # identity map: no query after the first load

    def _stage_row(self, code: str) -> StageResult:
        return self.stage_rows[code]

    def _heartbeat(self) -> None:
        self.run.locked_until = now() + timedelta(seconds=LOCK_SECONDS)

    def _event(self, code: str) -> str:
        return sse("stage", stage_dict(self.stage_rows[code], self.rule_rows.get(code, [])))

    def begin(self, code: str) -> str:
        """Stream 'running' immediately. Not committed on its own (saves a DB round trip);
        it is saved together with the stage's result in finish()."""
        row = self._stage_row(code)
        row.status, row.started_at = "running", now()
        return self._event(code)

    def finish(self, report: StageReport) -> str:
        self._heartbeat()
        row = self._stage_row(report.stage)
        row.status = report.status
        row.summary = report.summary
        row.skip_reason = report.skipped_reason
        row.output = report.output
        row.finished_at = now()
        row.duration_ms = int((row.finished_at - row.started_at).total_seconds() * 1000) if row.started_at else 0
        rows = [RuleRow(run_id=self.run_id, stage_code=report.stage, rule_code=rule.code,
                        outcome=rule.outcome, message=rule.message, evidence=rule.evidence) for rule in report.rules]
        self.session.add_all(rows)
        self.rule_rows[report.stage] = rows
        self.reports[report.stage] = report
        self.session.commit()  # saved BEFORE it is streamed
        return self._event(report.stage)

    def skip(self, codes: list[str], reason: str) -> Iterator[str]:
        for code in codes:
            row = self._stage_row(code)
            row.status, row.skip_reason, row.summary = "skipped", reason, f"Skipped: {reason}"
            self.reports[code] = StageReport(code, NAMES[code], skipped_reason=reason, summary=row.summary)
        self.session.commit()
        for code in codes:
            yield self._event(code)

    def reset(self) -> None:
        """Start (or restart) cleanly: clear any previous attempt's stage + rule rows."""
        self.session.execute(delete(RuleRow).where(RuleRow.run_id == self.run_id))
        self.session.execute(delete(StageResult).where(StageResult.run_id == self.run_id))
        for seq, (code, name) in enumerate(STAGES):
            row = StageResult(run_id=self.run_id, stage_code=code, stage_name=name, seq=seq, status="pending", output={})
            self.stage_rows[code] = row
            self.session.add(row)
        self.session.commit()

    # ---- the run ------------------------------------------------------------------

    def execute(self) -> Iterator[str]:
        try:
            self.reset()
            yield sse("init", {"run": run_summary(self.run), "stages": [{"code": c, "name": n} for c, n in STAGES], "mode": "live"})
            yield from self._run_stages()
        except Exception as exc:  # fail closed on any unexpected error
            self.session.rollback()
            yield from self._fail_closed(exc)
        finally:
            self.session.close()

    def _run_stages(self) -> Iterator[str]:
        master = load_master(self.session)
        priors = load_priors(self.session, self.run_id)
        run = self.run
        self.ctx.pdf_bytes = self.session.scalar(select(Run.file_bytes).where(Run.id == self.run_id))

        # S0 Intake -----------------------------------------------------------------
        yield self.begin("S0")
        intake = check_intake(self.ctx.pdf_bytes)
        self.ctx.file_hash = intake.file_hash
        rules = []
        if not intake.ok:
            rules.append(RuleResult("FILE-INVALID", "S0", "hold", intake.problem, {"size": intake.file_size},
                                    "AP clerk: obtain a readable PDF of the invoice from the vendor."))
        else:
            rules.append(RuleResult("FILE-OK", "S0", "pass", f"Valid PDF, {intake.file_size / 1024:.0f} KB, fingerprinted.",
                                    {"sha256": intake.file_hash}))
            dup = check_file_duplicate(intake.file_hash, priors)
            if dup:
                rules.append(dup)
                same_file = [p for p in priors if p.file_hash == intake.file_hash]
                run.related_run_id = same_file[-1].run_id  # link the trail to the earlier run
        self.early_rules += rules
        yield self.finish(StageReport("S0", "Intake", rules,
                                      intake.problem or ("Identical file already approved" if any(r.outcome == "reject" for r in rules)
                                                         else "File accepted"), {"sha256": intake.file_hash}))
        if not intake.ok:
            yield from self._conclude_early(["S1", "S2", "S3", "S4", "S5", "S6", "S7"], "the file could not be accepted")
            return
        if any(r.outcome == "reject" for r in rules):
            yield from self._conclude_early(["S1", "S2", "S3", "S4", "S5", "S6", "S7"],
                                            "this exact file was already approved; nothing new to check")
            return

        # S1 Read ------------------------------------------------------------------
        yield self.begin("S1")
        read = read_pdf(self.ctx.pdf_bytes)
        run.page_count, run.is_scanned = read.page_count or None, read.is_scanned if read.ok else None
        if not read.ok:
            rule = RuleResult("DOC-UNREADABLE", "S1", "hold", read.problem, {}, "AP clerk: obtain a readable copy from the vendor.")
            self.early_rules.append(rule)
            yield self.finish(StageReport("S1", "Read document", [rule], read.problem))
            yield from self._conclude_early(["S2", "S3", "S4", "S5", "S6", "S7"], "the PDF could not be read")
            return
        self.ctx.text, self.ctx.is_scanned = read.text, read.is_scanned
        kind = "scanned image (no text layer)" if read.is_scanned else f"text PDF ({len(read.text)} characters)"
        yield self.finish(StageReport("S1", "Read document",
                                      [RuleResult("DOC-READ", "S1", "pass", f"{read.page_count} page(s), {kind}.")],
                                      f"{read.page_count} page(s), {kind}",
                                      {"pages": read.page_count, "is_scanned": read.is_scanned, "text_chars": len(read.text)}))

        # S2 Extract (AI) ------------------------------------------------------------------
        yield self.begin("S2")
        invoice_row = self.session.scalar(select(Invoice).where(Invoice.run_id == self.run_id))
        if invoice_row is not None and invoice_row.extraction.get("data"):
            self.ctx.extraction = InvoiceExtraction.model_validate(invoice_row.extraction["data"])
            report = StageReport("S2", "Extract (AI)", [RuleResult(
                "EXT-REUSED", "S2", "pass", f"Reused the extraction saved by an earlier attempt ({run.model_used}); no second AI call.")],
                f"Reused saved extraction ({run.model_used})", {"model": run.model_used, "reused": True})
        else:
            result = extract_invoice(self.ctx.pdf_bytes)
            attempts = [{"model": a.model, "ok": a.ok, "ms": a.duration_ms, "error": a.error} for a in result.attempts]
            if not result.ok:
                rule = RuleResult("EXT-FAILED", "S2", "hold",
                                  "The AI reader could not extract the invoice (" + "; ".join(
                                      f"{a.model}: {a.error}" for a in result.attempts) + ").",
                                  {"attempts": attempts}, "Retry later, or key the invoice manually.")
                self.early_rules.append(rule)
                yield self.finish(StageReport("S2", "Extract (AI)", [rule], "Extraction failed on all models (fail closed)",
                                              {"attempts": attempts}))
                yield from self._conclude_early(["S3", "S4", "S5", "S6", "S7"], "nothing was extracted")
                return
            self.ctx.extraction = result.data
            run.model_used = result.model_used
            invoice_row = invoice_row or Invoice(run_id=self.run_id)
            invoice_row.extraction = {"data": result.data.model_dump(), "attempts": attempts}
            self.session.add(invoice_row)
            fallback = " (fallback model)" if len(result.attempts) > 1 else ""
            report = StageReport("S2", "Extract (AI)", [RuleResult(
                "EXT-OK", "S2", "pass",
                f"Read by {result.model_used}{fallback} in {result.attempts[-1].duration_ms / 1000:.1f}s: "
                f"{len(result.data.line_items)} line(s), document type '{result.data.document_type}'.",
                {"attempts": attempts})],
                f"Extracted by {result.model_used}{fallback}", {"model": result.model_used, "attempts": attempts,
                                                                 "extraction": result.data.model_dump()})
        yield self.finish(report)
        ex = self.ctx.extraction
        invoice_row.document_type = ex.document_type
        invoice_row.vendor_name_raw, invoice_row.vendor_gstin_raw = ex.vendor_name, ex.vendor_gstin
        invoice_row.invoice_number_raw, invoice_row.po_reference_raw = ex.invoice_number, ex.po_reference
        invoice_row.bank_account_raw, invoice_row.bank_ifsc_raw = ex.bank_account_number, ex.bank_ifsc
        invoice_row.service_period = ex.service_period
        self.session.commit()

        # S3 Validate ------------------------------------------------------------------
        yield self.begin("S3")
        inv, report = validate(ex, self.ctx.text, self.ctx.is_scanned, date.today())
        self.ctx.invoice = inv
        invoice_row.invoice_number_norm = inv.invoice_number_norm
        invoice_row.invoice_date, invoice_row.due_date = inv.invoice_date, inv.due_date
        invoice_row.currency = inv.currency
        invoice_row.subtotal, invoice_row.cgst, invoice_row.sgst = inv.subtotal, inv.cgst, inv.sgst
        invoice_row.igst, invoice_row.tax_total, invoice_row.total = inv.igst, inv.tax_total, inv.total
        yield self.finish(report)

        # S4 Vendor ----------------------------------------------------------------------
        yield self.begin("S4")
        vendor, report = check_vendor(inv, master)
        self.ctx.vendor = vendor
        invoice_row.vendor_id = vendor.vendor.id if vendor.vendor else None
        invoice_row.vendor_match_method = vendor.method
        yield self.finish(report)

        # S5 Duplicates -------------------------------------------------------------------
        yield self.begin("S5")
        yield self.finish(check_duplicates(inv, vendor, priors, lookup_po(inv.po_reference_norm, master)))

        # S6 PO match ----------------------------------------------------------------------
        yield self.begin("S6")
        po, report = match_po(inv, vendor, master)
        self.ctx.po = po
        invoice_row.po_id = po.id if po else None
        invoice_row.po_match_method = "explicit" if po else "none"
        yield self.finish(report)

        # S7 Reconcile ---------------------------------------------------------------------
        yield self.begin("S7")
        report = reconcile(inv, po, vendor)
        self.ctx.matches = match_lines(inv, po) if po and inv.lines else []
        yield self.finish(report)

        yield from self._decide_explain_record()

    def _conclude_early(self, skipped: list[str], reason: str) -> Iterator[str]:
        yield from self.skip(skipped, reason)
        yield from self._decide_explain_record()

    # ---- S8 / S9 / S10 -----------------------------------------------------------------

    def _decide_explain_record(self) -> Iterator[str]:
        # S8 Decide: compute, then COMMIT the verdict and (if approved) the ledger posting
        # in ONE transaction, so an approval can never exist without its ledger lines.
        yield self.begin("S8")
        check_stages = [self.reports[c] for c in ("S3", "S4", "S5", "S6", "S7") if c in self.reports]
        decision = decide(check_stages, self.early_rules)
        decision, posted = self._commit_decision(decision)
        yield self.finish(decision.report)

        # S9 Explain (AI) ------------------------------------------------------------------
        yield self.begin("S9")
        facts = self._facts(decision)
        try:
            explanation = explain(facts, prefer_model=self.run.model_used)
        except Exception:  # never let the explanation affect the outcome
            from .explain import Explanation, template_explanation
            explanation = Explanation(template_explanation(facts), "template", [])
        run = self.run
        run.explanation, run.explanation_source = explanation.text, explanation.source
        note = f" ({explanation.rejected_reason}; used template)" if explanation.rejected_reason else ""
        yield self.finish(StageReport("S9", "Explain (AI)", [RuleResult(
            "EXPLAIN", "S9", "info", f"Explanation written by {'AI' if explanation.source == 'llm' else 'template'}{note}.",
            {"source": explanation.source,
             "attempts": [{"model": a.model, "ok": a.ok, "ms": a.duration_ms, "error": a.error} for a in explanation.attempts]})],
            "Explanation by AI (grounded in rule results)" if explanation.source == "llm" else f"Template explanation{note}",
            {"text": explanation.text, "source": explanation.source}))

        # S10 Record -----------------------------------------------------------------------
        yield self.begin("S10")
        run = self.run
        run.status, run.finished_at, run.locked_until = "completed", now(), None
        if posted:
            msg = f"Posted {len(posted)} ledger entr{'y' if len(posted) == 1 else 'ies'} to {self.ctx.po.po_number}: " + "; ".join(posted) + "."
            rule = RuleResult("REC-LEDGER", "S10", "pass", msg, {"entries": len(posted)})
        else:
            rule = RuleResult("REC-LEDGER", "S10", "info", f"No ledger posting (verdict {decision.verdict.upper()}).")
        outcome = {"approve": "Approved for payment", "reject": "Rejected", "hold": "Held for review"}[decision.verdict]
        yield self.finish(StageReport("S10", "Record", [rule], f"{outcome}; run saved to history", {"ledger_entries": posted}))
        self.session.refresh(run)
        yield sse("complete", {"run": run_summary(run)})

    def _commit_decision(self, decision: Decision) -> tuple[Decision, list[str]]:
        run, posted = self.run, []
        if decision.verdict == "approve":
            try:
                posted = post_ledger(self.session, self.run_id, self.ctx.po, self.ctx.matches or [],
                                     f"{self.run.display_id} invoice {self.ctx.invoice.invoice_number_raw}")
            except BalanceChanged as exc:
                self.session.rollback()
                decision = _override(decision, RuleResult(
                    "LEDGER-CHANGED", "S8", "hold", str(exc), {},
                    "Reviewer: another invoice drew down this PO while this one was processing; re-check the balance."))
            except IntegrityError:
                self.session.rollback()
                decision = _override(decision, RuleResult(
                    "DUP-RACE", "S8", "hold",
                    "The database refused a second approval of the same vendor + invoice number (another copy was approved "
                    "at the same moment). Safety net D-025.", {},
                    "Reviewer: confirm this is a duplicate of the copy that was approved."))
                posted = []
        run = self.run
        run.system_verdict = decision.verdict  # written once; DB trigger blocks any later change
        run.final_outcome = {"approve": "approved", "reject": "rejected", "hold": "pending_review"}[decision.verdict]
        run.resolved_at = now() if decision.verdict != "hold" else None
        run.next_action = decision.next_action
        self.session.commit()
        return decision, posted

    def _facts(self, decision: Decision) -> Facts:
        inv = self.ctx.invoice
        vendor = self.ctx.vendor.vendor.legal_name if self.ctx.vendor and self.ctx.vendor.vendor else (inv.vendor_name if inv else None)
        all_rules = [r for rep in self.reports.values() for r in rep.rules]
        # Notable observations only matter for an approval; for a Hold/Reject they are noise.
        notes = [r for r in all_rules if (r.code == "TOL-PRICE" and r.outcome == "pass" and r.evidence.get("impact", "0") not in ("0", "0.00"))
                 or (r.outcome == "info" and r.code not in ("EXPLAIN",))][:3] if decision.verdict == "approve" else []
        # Same count as S8's DEC-APPROVE message, so the screen never shows two different numbers.
        check_rules = [r for code in ("S3", "S4", "S5", "S6", "S7") if code in self.reports for r in self.reports[code].rules]
        return Facts(
            verdict=decision.verdict, vendor=vendor, invoice_number=inv.invoice_number_raw if inv else None,
            total=rupees(inv.total) if inv and inv.total is not None else None,
            po_number=self.ctx.po.po_number if self.ctx.po else None,
            checks_passed=sum(1 for r in check_rules if r.outcome == "pass"),
            reasons=decision.reasons, notes=notes, next_action=decision.next_action,
            extracted=self.ctx.extraction is not None,
            skipped_reason=next((rep.skipped_reason for rep in self.reports.values() if rep.skipped_reason), None),
        )

    def _fail_closed(self, exc: Exception) -> Iterator[str]:
        """Unexpected error: record it, and make sure the run ends HELD, never approved."""
        message = f"Unexpected error ({type(exc).__name__}): the run was stopped and held for review."
        with new_session() as session:
            run = session.get(Run, self.run_id)
            if run.system_verdict is None:
                run.system_verdict, run.final_outcome = "hold", "pending_review"
                run.next_action = "Engineering: check the error, then re-run this invoice."
                run.explanation, run.explanation_source = message, "template"
            run.status, run.finished_at, run.locked_until = "completed", now(), None
            for row in session.scalars(select(StageResult).where(StageResult.run_id == self.run_id,
                                                                StageResult.status.in_(("pending", "running")))):
                row.status, row.skip_reason, row.summary = "failed" if row.status == "running" else "skipped", message, message
            session.commit()
            yield sse("error", {"message": message})
            yield sse("complete", {"run": run_summary(run)})


def _override(decision: Decision, rule: RuleResult) -> Decision:
    report = StageReport("S8", "Decide", [rule, RuleResult("DEC-HOLD", "S8", "info", f"HOLD because of: {rule.code}.",
                                                            {"triggered_by": [rule.code]})],
                         f"HOLD: {rule.code}", {"verdict": "hold", "triggered_by": [rule.code]})
    return Decision("hold", [rule], rule.action, report)
