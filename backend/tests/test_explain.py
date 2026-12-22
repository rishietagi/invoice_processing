"""S9 safety: the explanation can never invent numbers, and is template-only when nothing was read."""

from app.explain import Facts, explain, template_explanation, vet_draft
from app.rules.results import RuleResult

DUP = RuleResult("DUP-FILE", "S0", "reject", "This exact file was already processed and APPROVED in RUN-0002.",
                 action="Do not pay. This file has already been approved for payment.")


def approved_facts() -> Facts:
    note = RuleResult("TOL-PRICE", "S7", "pass", "Line 2: overcharge ₹60.00 is within tolerance (limit ₹120.00).")
    return Facts("approve", "Apex Office Supplies Pvt Ltd", "INV-0042", "₹70,398.80", "PO-4471", 21, [], [note],
                 "Release for payment on the due date.")


def test_draft_with_only_given_numbers_is_accepted():
    facts = approved_facts()
    assert vet_draft("Approved: INV-0042 for ₹70,398.80 on PO-4471; the ₹60.00 overcharge is within the ₹120.00 limit.",
                     facts.as_text()) is None


def test_draft_inventing_a_number_is_rejected():
    facts = approved_facts()
    reason = vet_draft("Approved, saving ₹1,500.00 versus last month.", facts.as_text())
    assert reason and "1500" in reason


def test_overlong_draft_is_rejected():
    assert vet_draft("word " * 400, approved_facts().as_text())


def test_nothing_read_means_template_only_and_no_invented_problems():
    """The bug found in step 5.3: the AI called skipped fields 'missing'. Now the AI is not asked at all."""
    facts = Facts("reject", None, None, None, None, 0, [DUP], [], DUP.action, extracted=False,
                  skipped_reason="this exact file was already approved; nothing new to check")
    result = explain(facts)
    assert result.source == "template" and result.attempts == []
    assert "missing" not in result.text.lower() and "RUN-0002" in result.text


def test_template_for_approval_mentions_checks_and_note():
    text = template_explanation(approved_facts())
    assert text.startswith("Approved") and "21 checks" in text and "₹60.00" in text
