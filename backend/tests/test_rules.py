"""Every rule, proven on exact values. Each test changes ONE thing from the happy path."""

from decimal import Decimal

from app.rules.engine import evaluate
from app.validators import gstin_check_char

from .conftest import TODAY, build_master, prior


def valid_gstin(first_14: str) -> str:
    return first_14 + gstin_check_char(first_14)


def run(extraction, master, text, priors=None, scanned=False, file_hash=""):
    return evaluate(extraction, text, scanned, master, priors or [], TODAY, file_hash)


def codes(evaluation, outcome):
    rules = [r for s in evaluation.stages for r in s.rules] + evaluation.intake_rules
    return {r.code for r in rules if r.outcome == outcome}


def with_line(extraction, index, **changes):
    lines = [ln.model_copy() for ln in extraction.line_items]
    lines[index] = lines[index].model_copy(update=changes)
    return extraction.model_copy(update={"line_items": lines})


# ---- happy path ---------------------------------------------------------------------

def test_happy_path_approves(happy, master, happy_text):
    ev = run(happy, master, happy_text)
    assert ev.decision.verdict == "approve", [r.message for r in ev.decision.reasons]
    assert codes(ev, "hold") == set() and codes(ev, "reject") == set()
    assert ev.vendor.method == "gstin" and ev.po.po_number == "PO-4471"
    assert all(s.status == "passed" for s in ev.stages)


def test_near_miss_one_percent_is_within_tolerance(happy, master, happy_text):
    """Pens billed 121.20 vs 120.00 (+1%): overcharge 60 <= limit min(2% of 6,000, 500) = 120."""
    ev = run(happy, master, happy_text)
    pens = next(r for r in ev.rule("TOL-PRICE") if r.evidence["line"] == 2)
    assert pens.outcome == "pass"
    assert pens.evidence["impact"] == "60.00" and pens.evidence["limit"] == "120.00"
    assert "within tolerance" in pens.message


# ---- S3 validation -----------------------------------------------------------------------

def test_missing_invoice_number_holds_never_rejects(happy, master, happy_text):
    ev = run(happy.model_copy(update={"invoice_number": None}), master, happy_text)
    assert ev.decision.verdict == "hold"
    assert "EXT-MISSING-FIELD" in codes(ev, "hold")


def test_misread_total_is_caught_by_grounding_and_math(happy, master, happy_text):
    """The Phase 3 interview question: Gemini reads 1,18,000 as 1,81,000-style errors."""
    ev = run(happy.model_copy(update={"total": "70938.80"}), master, happy_text)
    assert ev.decision.verdict == "hold"
    assert {"EXT-UNGROUNDED", "EXT-MATH"} <= codes(ev, "hold")


def test_gst_total_not_printed_is_accepted_only_when_derived_from_verified_lines(happy, master, happy_text):
    """Real Gemini behaviour (step 5.2): it returned a GST total the invoice never prints. Accepted only
    because CGST + SGST are both verified in the text and add up to it exactly; labelled 'derived'."""
    ev = run(happy, master, happy_text)
    grounding = ev.rule("EXT-GROUNDING")[0]
    assert grounding.outcome == "pass" and grounding.evidence["derived"]


def test_unprinted_gst_total_that_does_not_add_up_is_held(happy, master, happy_text):
    ev = run(happy.model_copy(update={"tax_total": "10783.80"}), master, happy_text)
    assert "EXT-UNGROUNDED" in codes(ev, "hold")


def test_scanned_misread_still_caught_by_arithmetic(happy, master, happy_text):
    ev = run(happy.model_copy(update={"total": "70938.80"}), master, "", scanned=True)
    assert "EXT-MATH" in codes(ev, "hold")
    assert "EXT-GROUNDING" in codes(ev, "info")  # grounding impossible on a scan, said openly


def test_bad_gstin_check_digit_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"vendor_gstin": "29AABCA4521K1ZR"}), master, happy_text)
    assert "EXT-FORMAT" in codes(ev, "hold")


def test_future_dated_invoice_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"invoice_date": "15-12-2027"}), master, happy_text)
    assert "EXT-DATE-RANGE" in codes(ev, "hold")


def test_invoice_billed_to_another_company_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"buyer_gstin": "27AADCB7781M1Z3"}), master, happy_text)
    assert "EXT-BILL-TO" in codes(ev, "hold")


def test_credit_note_is_not_processed_as_invoice(happy, master, happy_text):
    ev = run(happy.model_copy(update={"document_type": "credit_note"}), master, happy_text)
    assert "EXT-NOT-INVOICE" in codes(ev, "hold")


def test_model_flagging_critical_field_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"low_confidence_fields": ["total"]}), master, happy_text)
    assert "EXT-LOW-CONFIDENCE" in codes(ev, "hold")


# ---- S4 vendor ---------------------------------------------------------------------------

def test_unknown_vendor_holds(happy, master):
    ev = run(happy.model_copy(update={"vendor_name": "Nimbus Traders", "vendor_gstin": valid_gstin("29AANFN4321B1Z")}),
             master, "", scanned=True)
    assert "VEN-UNKNOWN" in codes(ev, "hold")
    assert ev.stages[2].status == "skipped"  # duplicate history can't be matched without a vendor
    assert ev.decision.verdict == "hold"


def test_blocked_vendor_matched_by_gstin_rejects(happy, master):
    ev = run(happy.model_copy(update={"vendor_name": "Zenith Print House", "vendor_gstin": "29AAJFZ2209D1Z5",
                                      "po_reference": "PO-4478"}), master, "", scanned=True)
    assert "VEN-BLOCKED" in codes(ev, "reject")
    assert ev.decision.verdict == "reject"


def test_blocked_vendor_matched_by_name_only_holds_not_rejects(happy, master):
    ev = run(happy.model_copy(update={"vendor_name": "Zenith Print House", "vendor_gstin": None}), master, "", scanned=True)
    assert "VEN-BLOCKED" in codes(ev, "hold") and ev.decision.verdict == "hold"


def test_name_match_with_unregistered_gstin_holds(happy, master):
    """Possible impostor: the right vendor name, but a (valid) GSTIN that isn't theirs."""
    ev = run(happy.model_copy(update={"vendor_gstin": valid_gstin("29AABCA9999K1Z")}), master, "", scanned=True)
    assert "VEN-GSTIN-NOT-ON-FILE" in codes(ev, "hold")
    assert "EXT-FORMAT" not in codes(ev, "hold")


def test_vendor_without_gstin_holds(happy, master):
    ev = run(happy.model_copy(update={"vendor_gstin": None}), master, "", scanned=True)
    assert "VEN-NO-GSTIN" in codes(ev, "hold")


# ---- S5 duplicates -------------------------------------------------------------------------

def test_disguised_exact_duplicate_rejects(happy, master, happy_text):
    """EC-A headline: INV-0042 already approved; resubmitted as 'INV42'."""
    ev = run(happy.model_copy(update={"invoice_number": "INV42"}), master, happy_text.replace("INV-0042", "INV42"),
             priors=[prior(3)])
    assert "DUP-EXACT" in codes(ev, "reject")
    assert ev.decision.verdict == "reject"


def test_same_number_different_total_holds(happy, master, happy_text):
    ev = run(happy, master, happy_text, priors=[prior(3, total="65000.00")])
    assert "DUP-NUMBER-CONFLICT" in codes(ev, "hold")


def test_duplicate_of_pending_invoice_holds(happy, master, happy_text):
    ev = run(happy, master, happy_text, priors=[prior(3, outcome="pending_review")])
    assert "DUP-IN-QUEUE" in codes(ev, "hold")


def test_resubmission_after_rejection_is_allowed(happy, master, happy_text):
    ev = run(happy, master, happy_text, priors=[prior(3, outcome="rejected")])
    assert "DUP-PREVIOUSLY-REJECTED" in codes(ev, "info")
    assert ev.decision.verdict == "approve"


def test_identical_file_already_approved_rejects(happy, master, happy_text):
    ev = run(happy, master, happy_text, priors=[prior(3, file_hash="abc")], file_hash="abc")
    assert "DUP-FILE" in codes(ev, "reject")


def test_identical_file_after_failed_run_is_reprocessed(happy, master, happy_text):
    ev = run(happy, master, happy_text, priors=[prior(3, number=None, outcome=None, file_hash="abc")], file_hash="abc")
    assert "DUP-FILE-RETRY" in codes(ev, "info")
    assert ev.decision.verdict == "approve"


# ---- S6 PO match -------------------------------------------------------------------------

def test_no_po_number_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"po_reference": None}), master, happy_text)
    assert "PO-MISSING" in codes(ev, "hold")
    assert ev.stages[4].status == "skipped"  # nothing to reconcile against, and the trail says so


def test_po_reference_formatting_is_tolerated(happy, master, happy_text):
    ev = run(happy.model_copy(update={"po_reference": "PO 4471"}), master, happy_text.replace("PO-4471", "PO 4471"))
    assert ev.po is not None and ev.po.po_number == "PO-4471"


def test_po_of_another_vendor_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"po_reference": "PO-4472"}), master, happy_text.replace("PO-4471", "PO-4472"))
    assert "PO-VENDOR-MISMATCH" in codes(ev, "hold")


def test_closed_po_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"po_reference": "PO-4469"}), master, happy_text.replace("PO-4471", "PO-4469"))
    assert "PO-CLOSED" in codes(ev, "hold")


def test_unknown_po_holds(happy, master, happy_text):
    ev = run(happy.model_copy(update={"po_reference": "PO-9999"}), master, happy_text.replace("PO-4471", "PO-9999"))
    assert "PO-NOT-FOUND" in codes(ev, "hold")


# ---- S7 reconcile ------------------------------------------------------------------------

def test_price_over_tolerance_holds_with_evidence(happy, master):
    """Pens at 132.00 (+10%): overcharge 600 > limit 120."""
    ex = with_line(happy, 1, unit_price="132.00", amount="6600.00")
    ex = ex.model_copy(update={"subtotal": "60200.00", "cgst_amount": "5418.00", "sgst_amount": "5418.00",
                               "tax_total": "10836.00", "total": "71036.00"})
    ev = run(ex, master, "", scanned=True)
    rule = next(r for r in ev.rule("TOL-PRICE") if r.outcome == "hold")
    assert rule.evidence["impact"] == "600.00" and rule.evidence["limit"] == "120.00"
    assert ev.decision.verdict == "hold"


def test_absolute_cap_applies_on_big_lines(happy, master):
    """Paper: 200 x 250 = 50,000. 2% would be 1,000 but the ₹500 cap is tighter -> +3/ream (600) holds."""
    ex = with_line(happy, 0, unit_price="253.00", amount="50600.00")
    ex = ex.model_copy(update={"subtotal": "60260.00", "cgst_amount": "5423.40", "sgst_amount": "5423.40",
                               "tax_total": "10846.80", "total": "71106.80"})
    ev = run(ex, master, "", scanned=True)
    rule = next(r for r in ev.rule("TOL-PRICE") if r.evidence["line"] == 1)
    assert rule.outcome == "hold" and rule.evidence["limit"] == "500.00"


def test_small_under_billing_is_info_large_is_hold(happy, master):
    small = with_line(happy, 1, unit_price="114.00", amount="5700.00")  # -5%
    small = small.model_copy(update={"subtotal": "59300.00", "cgst_amount": "5337.00", "sgst_amount": "5337.00",
                                     "tax_total": "10674.00", "total": "69974.00"})
    assert "TOL-UNDER" in codes(run(small, master, "", scanned=True), "info")
    large = with_line(happy, 1, unit_price="96.00", amount="4800.00")  # -20%
    large = large.model_copy(update={"subtotal": "58400.00", "cgst_amount": "5256.00", "sgst_amount": "5256.00",
                                     "tax_total": "10512.00", "total": "68912.00"})
    assert "TOL-UNDER" in codes(run(large, master, "", scanned=True), "hold")


def test_po_overrun_across_split_invoices_holds(happy, master, happy_text):
    """EC-C mechanics: only 30 reams still open on PO-4471 line 1; invoice bills 200."""
    ev = run(happy, build_master({("PO-4471", 1): Decimal("30")}), happy_text)
    rule = next(r for r in ev.rule("LEDGER-OVERRUN"))
    assert rule.outcome == "hold"
    assert "170" in rule.message  # 200 billed - 30 open = 170 over


def test_line_matched_by_description_when_no_item_code(happy, master, happy_text):
    ex = with_line(happy, 2, item_code=None, description="Stapler heavy duty 24/6")
    ev = run(ex, master, happy_text)
    match = next(r for r in ev.rule("LINE-MATCH"))
    assert any(m["method"] == "description" for m in match.evidence["matches"])


def test_item_not_on_po_holds(happy, master):
    ex = with_line(happy, 2, item_code=None, description="Executive leather chair")
    ev = run(ex, master, "", scanned=True)
    assert "LINE-UNMATCHED" in codes(ev, "hold")


def test_igst_on_intra_state_supply_holds(happy, master):
    ex = happy.model_copy(update={"cgst_amount": None, "sgst_amount": None, "igst_amount": "10738.80"})
    ev = run(ex, master, "", scanned=True)
    assert "TAX-TYPE" in codes(ev, "hold")


def test_wrong_gst_amount_holds(happy, master):
    ex = happy.model_copy(update={"cgst_amount": "2983.00", "sgst_amount": "2983.00", "tax_total": "5966.00",
                                  "total": "65626.00"})  # 10% instead of 18%
    ev = run(ex, master, "", scanned=True)
    assert "TAX-RATE" in codes(ev, "hold")


# ---- S8 decide ---------------------------------------------------------------------------

def test_reject_outranks_hold(happy, master, happy_text):
    ev = run(happy.model_copy(update={"invoice_number": "INV42", "po_reference": None}), master,
             happy_text.replace("INV-0042", "INV42"), priors=[prior(3)])
    assert ev.decision.verdict == "reject"


def test_every_hold_lists_all_problems_not_just_the_first(happy, master):
    """D-003: collect all exceptions in one pass."""
    ex = happy.model_copy(update={"buyer_gstin": "27AADCB7781M1Z3", "po_reference": "PO-4469"})
    ev = run(ex, master, "", scanned=True)
    assert {"EXT-BILL-TO", "PO-CLOSED"} <= {r.code for r in ev.decision.reasons}


def test_next_action_comes_from_the_triggering_rule(happy, master, happy_text):
    ev = run(happy.model_copy(update={"po_reference": None}), master, happy_text)
    assert "PO" in ev.decision.next_action
