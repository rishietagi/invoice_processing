"""Runs S3-S8 in order on already-extracted data. Used by tests directly; the live pipeline
(step 5.3) calls the same stage functions one by one so it can save and stream each stage."""

from dataclasses import dataclass, field
from datetime import date

from ..extraction.schema import InvoiceExtraction
from .context import MasterData, NormInvoice, PoRecord, PriorInvoice
from .results import RuleResult, StageReport
from .s3_validate import validate
from .s4_vendor import VendorMatch, check_vendor
from .s5_duplicates import check_duplicates, check_file_duplicate
from .s6_po import lookup_po, match_po
from .s7_reconcile import reconcile
from .s8_decide import Decision, decide


@dataclass
class Evaluation:
    invoice: NormInvoice
    vendor: VendorMatch
    po: PoRecord | None
    stages: list[StageReport]
    decision: Decision
    intake_rules: list[RuleResult] = field(default_factory=list)

    def rule(self, code: str) -> list[RuleResult]:
        rules = [r for s in self.stages for r in s.rules] + self.intake_rules + (self.decision.report.rules if self.decision.report else [])
        return [r for r in rules if r.code == code]


def evaluate(
    extraction: InvoiceExtraction,
    pdf_text: str,
    is_scanned: bool,
    master: MasterData,
    priors: list[PriorInvoice],
    today: date,
    file_hash: str = "",
) -> Evaluation:
    intake = [r for r in [check_file_duplicate(file_hash, priors)] if r] if file_hash else []
    invoice, s3 = validate(extraction, pdf_text, is_scanned, today)
    vendor, s4 = check_vendor(invoice, master)
    s5 = check_duplicates(invoice, vendor, priors, lookup_po(invoice.po_reference_norm, master))
    po, s6 = match_po(invoice, vendor, master)
    s7 = reconcile(invoice, po, vendor)
    stages = [s3, s4, s5, s6, s7]
    decision = decide(stages, intake)
    return Evaluation(invoice, vendor, po, stages, decision, intake)
