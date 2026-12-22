"""Phase 6 edge cases, tested on the SAME invoices the demo uses (samples/*.pdf), with their real text layer.

EC-A  disguised duplicate      02 (exact, REJECT) and 03 (suspected, HOLD)
EC-C  split invoices overrun   04 (split 1, APPROVE) then 05 (split 2, HOLD)
EC-D  scan, no PO number       06 (HOLD + suggested PO-4474)
EC-E  bank details changed     07 (HOLD, verify on the number on file)
"""

import dataclasses
from datetime import date
from decimal import Decimal

from app.rules.engine import evaluate
from app.rules.s5_duplicates import normalise_period
from scripts.make_samples import SAMPLES

from .conftest import TODAY, build_master, extraction_from_spec, prior, sample_text

HAPPY = "01_happy_path_apex_INV-0042.pdf"
DUP_EXACT = "02_dup_disguised_apex_INV42.pdf"
DUP_SUSPECT = "03_dup_suspect_apex_AOS-2026-118.pdf"
SPLIT1 = "04_split1_brightline_BIT-2026-0311.pdf"
SPLIT2 = "05_split2_brightline_BIT-2026-0329.pdf"

# RUN-0001: the happy path, approved. PO-4471 then has 300 / 50 / 20 still open.
APPROVED_HAPPY = prior(1, number="INV42", raw_number="INV-0042", total="70398.80", po_id=1)
AFTER_HAPPY = {("PO-4471", 1): Decimal(300), ("PO-4471", 2): Decimal(50), ("PO-4471", 3): Decimal(20)}


def run(name, priors=(), master=None):
    return evaluate(extraction_from_spec(SAMPLES[name]), sample_text(name), False,
                    master or build_master(), list(priors), TODAY)


def blocking(ev):
    return {r.code for s in ev.stages for r in s.rules if r.blocking}


# ---- every sample is clean on its own (no prior history) -----------------------------------

SCAN_NO_PO = "06_scan_no_po_kaveri_KPI-1187.pdf"
BANK_CHANGE = "07_bank_change_orbit_ORB-WH-2026-112.pdf"


def test_each_sample_alone_approves():
    for name in (HAPPY, DUP_EXACT, DUP_SUSPECT, SPLIT1, SPLIT2):
        ev = run(name)
        assert ev.decision.verdict == "approve", (name, [r.message for r in ev.decision.reasons])


# ---- EC-A ----------------------------------------------------------------------------------

def test_ec_a_disguised_exact_duplicate_is_rejected_by_the_duplicate_rule_alone():
    ev = run(DUP_EXACT, [APPROVED_HAPPY], build_master(AFTER_HAPPY))
    assert ev.decision.verdict == "reject"
    assert blocking(ev) == {"DUP-EXACT"}  # PO still has room: ONLY the duplicate rule stops it
    rule = ev.rule("DUP-EXACT")[0]
    assert "INV42" in rule.message and "INV-0042" in rule.message and "RUN-0001" in rule.message


def test_ec_a_suspected_duplicate_is_held_side_by_side():
    ev = run(DUP_SUSPECT, [APPROVED_HAPPY], build_master(AFTER_HAPPY))
    assert ev.decision.verdict == "hold"
    assert blocking(ev) == {"DUP-SUSPECT"}
    ev_ = ev.rule("DUP-SUSPECT")[0].evidence
    assert ev_["earlier_run"] == "RUN-0001" and ev_["days_apart"] == 3
    assert ev_["earlier_number"] == "INV-0042" and ev_["this_number"] == "AOS/2026/118"


def test_suspect_rule_ignores_different_totals():
    different = prior(1, number="INV42", raw_number="INV-0042", total="65000.00", po_id=1)
    assert "DUP-SUSPECT" not in blocking(run(DUP_SUSPECT, [different], build_master(AFTER_HAPPY)))


def test_suspect_rule_ignores_invoices_outside_the_window():
    old = prior(1, number="INV42", raw_number="INV-0042", po_id=1, invoice_date=date(2026, 10, 1))
    assert "DUP-SUSPECT" not in blocking(run(DUP_SUSPECT, [old], build_master(AFTER_HAPPY)))


def test_suspect_rule_ignores_other_pos():
    other_po = prior(1, number="INV42", raw_number="INV-0042", po_id=99)
    assert "DUP-SUSPECT" not in blocking(run(DUP_SUSPECT, [other_po], build_master(AFTER_HAPPY)))


def test_suspect_rule_ignores_rejected_history():
    rejected = prior(1, number="INV42", raw_number="INV-0042", po_id=1, outcome="rejected")
    assert run(DUP_SUSPECT, [rejected]).decision.verdict == "approve"


# ---- recurring POs (DUP-PERIOD) -------------------------------------------------------------

SUNRISE = dict(
    vendor_name="Sunrise Facility Services LLP", vendor_address="Bengaluru", vendor_gstin="29AAFFS3310Q1ZT",
    vendor_phone="+91 80 5550 0303", bank_name="State Bank of India", bank_account="39871120456", bank_ifsc="SBIN0040123",
)


def housekeeping(number: str, period: str | None):
    from scripts.invoice_pdf import InvoiceSpec, Line
    return InvoiceSpec(**SUNRISE, invoice_number=number, invoice_date="05-12-2026", due_date="04-01-2027",
                       po_number="PO-4473", service_period=period,
                       lines=[Line("Housekeeping services - Bengaluru office (monthly)", "9985", Decimal(1), "month",
                                   Decimal("85000.00"), "SFS-HK-MON")])


def run_spec(spec, priors=()):
    from scripts.invoice_pdf import render_invoice
    from app.extraction.pdf_reader import read_pdf
    return evaluate(extraction_from_spec(spec), read_pdf(render_invoice(spec)).text, False, build_master(), list(priors), TODAY)


def test_monthly_recurring_invoice_is_not_flagged_as_a_duplicate():
    """Same amount every month is NORMAL for rent/housekeeping: no alert fatigue."""
    november = prior(7, vendor_id=3, number="SFS1107", raw_number="SFS/11/07", total="100300.00", po_id=4,
                     invoice_date=date(2026, 11, 5), service_period="November 2026")
    ev = run_spec(housekeeping("SFS/12/07", "December 2026"), [november])
    assert ev.decision.verdict == "approve", [r.message for r in ev.decision.reasons]


def test_same_month_billed_twice_on_recurring_po_is_held():
    december = prior(7, vendor_id=3, number="SFS1207", raw_number="SFS/12/07", total="100300.00", po_id=4,
                     invoice_date=date(2026, 12, 5), service_period="Dec-2026")
    ev = run_spec(housekeeping("SFS/12/07-A", "December 2026"), [december])
    assert "DUP-PERIOD" in blocking(ev)


def test_recurring_invoice_without_period_is_held():
    assert "DUP-PERIOD-MISSING" in blocking(run_spec(housekeeping("SFS/12/09", None)))


def test_period_normalisation():
    assert normalise_period("December 2026") == normalise_period("Dec-2026") == normalise_period("12/2026") == "2026-12"
    assert normalise_period("1-31 Dec 2026") == "2026-12"


# ---- EC-D: scanned invoice, no PO number ------------------------------------------------------

def run_scan(name, master=None):
    """A scan has no text layer: grounding is impossible, arithmetic + format checks still apply."""
    return evaluate(extraction_from_spec(SAMPLES[name]), "", True, master or build_master(), [], TODAY)


def test_ec_d_no_po_is_held_never_auto_paid():
    ev = run_scan(SCAN_NO_PO)
    assert ev.decision.verdict == "hold"
    assert blocking(ev) == {"PO-MISSING"}  # nothing else wrong with it
    assert ev.stages[4].status == "skipped"  # nothing to reconcile until a person confirms the PO
    assert "EXT-GROUNDING" in {r.code for r in ev.stages[0].rules if r.outcome == "info"}  # said openly


def test_ec_d_suggests_the_right_po_with_evidence():
    ev = run_scan(SCAN_NO_PO)
    rule = ev.rule("PO-MISSING")[0]
    best = rule.evidence["suggestions"][0]
    assert best["po_number"] == "PO-4474" and best["strong"]
    assert best["lines_matched"] == "2/2"
    assert all("description" in line for line in best["lines"])  # no item codes on the scan: matched by wording
    assert "PO-4476 (closed)" in rule.evidence["excluded"]
    assert all(s["po_number"] != "PO-4475" for s in rule.evidence["suggestions"])  # pallets: nothing matches
    assert "PO-4474" in ev.decision.next_action


def test_ec_d_suggestion_respects_open_balance():
    nearly_used = build_master({("PO-4474", 1): Decimal(500)})  # only 500 boxes open, invoice bills 2,000
    best = run_scan(SCAN_NO_PO, nearly_used).rule("PO-MISSING")[0].evidence["suggestions"][0]
    assert best["po_number"] == "PO-4474" and not best["strong"]
    assert best["quantities_within_open_balance"] == "1/2"


# ---- EC-E: bank details changed --------------------------------------------------------------

def test_ec_e_perfect_invoice_with_new_bank_account_is_held():
    ev = run(BANK_CHANGE)
    assert ev.decision.verdict == "hold"
    assert blocking(ev) == {"BANK-MISMATCH"}  # "the most dangerous invoice passes every other check"
    rule = ev.rule("BANK-MISMATCH")[0]
    assert "••••4821" in rule.message and "••••7730" in rule.message  # masked, never the full number
    assert "018763004821" not in rule.message
    assert "+91 80 5550 0505" in rule.action  # the number ON FILE...
    assert "+91 80 5550 0999" not in rule.action  # ...never the one printed on the invoice


def test_ec_e_only_ifsc_changed_is_also_held():
    ex = extraction_from_spec(SAMPLES[BANK_CHANGE]).model_copy(
        update={"bank_account_number": "001405227730", "bank_ifsc": "YESB0000187"})
    ev = evaluate(ex, "", True, build_master(), [], TODAY)
    assert "BANK-MISMATCH" in blocking(ev)


def test_bank_details_formatting_differences_are_not_a_mismatch():
    ex = extraction_from_spec(SAMPLES[HAPPY]).model_copy(
        update={"bank_account_number": "5020 0041 8733 21", "bank_ifsc": "hdfc0004521"})
    ev = evaluate(ex, "", True, build_master(), [], TODAY)
    assert ev.rule("BANK-MATCH")[0].outcome == "pass"


def test_no_bank_details_on_invoice_is_fine():
    ex = extraction_from_spec(SAMPLES[HAPPY]).model_copy(update={"bank_account_number": None, "bank_ifsc": None})
    ev = evaluate(ex, "", True, build_master(), [], TODAY)
    assert ev.decision.verdict == "approve" and ev.rule("BANK-NOT-PRINTED")


def test_half_rate_on_cgst_sgst_invoice_is_correct_not_a_mismatch():
    """Found live on RUN-0007: the reader copied 'CGST @ 9%' into the line rate. 9% CGST + 9% SGST = 18%."""
    spec = SAMPLES[BANK_CHANGE]
    ex = extraction_from_spec(spec)
    ex = ex.model_copy(update={"line_items": [ex.line_items[0].model_copy(update={"gst_rate": "9"})]})
    ev = evaluate(ex, sample_text(BANK_CHANGE), False, build_master(), [], TODAY)
    assert "TAX-RATE" not in blocking(ev)
    assert blocking(ev) == {"BANK-MISMATCH"}


def test_genuinely_wrong_line_rate_still_holds():
    ex = extraction_from_spec(SAMPLES[BANK_CHANGE])
    ex = ex.model_copy(update={"line_items": [ex.line_items[0].model_copy(update={"gst_rate": "12"})]})
    assert "TAX-RATE" in blocking(evaluate(ex, "", True, build_master(), [], TODAY))


def test_happy_path_bank_matches():
    assert run(HAPPY).rule("BANK-MATCH")[0].outcome == "pass"


# ---- Fresh invoices 08-10 (independent of the demo sequence) ---------------------------------

SCAN_CLEAN = "08_scan_clean_kaveri_KPI-1203.pdf"
RECURRING = "09_text_recurring_sunrise_SFS-2026-1207.pdf"
BLOCKED = "10_text_blocked_zenith_ZPH-0871.pdf"


def test_fresh_scanned_invoice_in_another_layout_approves():
    ev = run_scan(SCAN_CLEAN)
    assert ev.decision.verdict == "approve", [r.message for r in ev.decision.reasons]
    match = ev.rule("LINE-MATCH")[0]
    assert match.evidence["matches"][0]["method"] == "description"  # no item codes in this layout


def test_fresh_recurring_service_invoice_approves_and_reads_classic_dates():
    ev = run(RECURRING)
    assert ev.decision.verdict == "approve", [r.message for r in ev.decision.reasons]
    assert str(ev.invoice.invoice_date) == "2026-12-05"  # "05 Dec 2026" parsed day-first
    assert any("service period" in r.message for r in ev.rule("DUP-CHECK"))


def test_fresh_blocked_vendor_is_rejected():
    ev = run(BLOCKED)
    assert ev.decision.verdict == "reject"
    assert blocking(ev) == {"VEN-BLOCKED"}


# ---- EC-C ----------------------------------------------------------------------------------

def test_ec_c_split_one_fits_the_po():
    ev = run(SPLIT1)
    assert ev.decision.verdict == "approve"
    assert {r.code for r in ev.rule("TAX-TYPE") if r.outcome == "pass"}  # IGST, inter-state, correct


def test_ec_c_split_two_overruns_after_split_one():
    # Split 1 approved: 60 laptops + 60 bags drawn down -> 40 + 40 open.
    after_split1 = build_master({("PO-4472", 1): Decimal(40), ("PO-4472", 2): Decimal(40)})
    split1 = prior(10, vendor_id=2, number="BIT20260311", raw_number="BIT/2026/0311", total="4492260.00", po_id=2,
                   invoice_date=date(2026, 12, 10))
    ev = run(SPLIT2, [split1], after_split1)
    assert ev.decision.verdict == "hold"
    assert blocking(ev) == {"LEDGER-OVERRUN"}  # totals differ, so not a duplicate: purely the cumulative overrun
    over = [r for r in ev.rule("LEDGER-OVERRUN") if r.outcome == "hold"]
    assert len(over) == 1 and "20" in over[0].message  # laptops 20 over; bags (40 of 40) fine
    assert any(r.outcome == "pass" and "40 of 40" in r.message for r in ev.rule("LEDGER-BALANCE"))
