"""S9: the plain-English explanation. The second (and last) place AI is used.

Safety rules:
  * the AI gets only the decision's FACTS (rule messages, numbers), never the PDF, so it
    cannot introduce anything new;
  * it writes the "why" paragraph only. The verdict shown on screen comes from the rules;
  * its text is GROUNDED too: every number it writes must appear in the facts it was given,
    otherwise we discard it and use the deterministic template instead;
  * any failure -> template. The explanation can never change or block the verdict.
"""

import time
from dataclasses import dataclass

from google.genai import types

from .extraction.gemini_client import Attempt, _client, _describe_error, model_chain
from .policy import get_policy
from .rules.parsing import numbers_in_text
from .rules.results import RuleResult
from .rules.s8_decide import Decision

MAX_CHARS = 900


@dataclass
class Facts:
    verdict: str
    vendor: str | None
    invoice_number: str | None
    total: str | None  # already formatted, e.g. ₹70,398.80
    po_number: str | None
    checks_passed: int
    reasons: list[RuleResult]
    notes: list[RuleResult]  # notable passes/infos (e.g. a near-miss within tolerance)
    next_action: str | None
    extracted: bool = True  # False when the invoice was never read (e.g. stopped at intake)
    skipped_reason: str | None = None

    def as_text(self) -> str:
        lines = [f"Verdict (decided by rules, final): {self.verdict.upper()}"]
        if self.extracted:
            lines += [
                f"Vendor: {self.vendor or 'not identified'}",
                f"Invoice number: {self.invoice_number or 'not printed on the invoice'}",
                f"Invoice total: {self.total or 'not printed on the invoice'}",
                f"Purchase order: {self.po_number or 'not matched'}",
                f"Checks passed: {self.checks_passed}",
            ]
        else:
            lines.append(f"Invoice details: NOT CHECKED (the remaining checks were skipped because {self.skipped_reason}). "
                         "Missing details are not problems.")
        if self.reasons:
            lines.append("Rules that stopped the invoice:")
            lines += [f"- {r.code}: {r.message}" for r in self.reasons]
        if self.notes:
            lines.append("Notable observations:")
            lines += [f"- {r.code}: {r.message}" for r in self.notes]
        if self.next_action:
            lines.append(f"Recommended next action: {self.next_action}")
        return "\n".join(lines)


PROMPT = """You write the explanation shown to an accounts-payable manager for an invoice decision.
The decision has ALREADY been made by deterministic rules. Do not change, soften or question it.

Write 2 to 4 short sentences in plain business English:
- start with what happened to the invoice and the single most important reason;
- mention any other problems briefly; for an approval, mention any notable observation;
- end with the recommended next action if there is one.
Use ONLY the facts below. Do not add numbers, names or reasons that are not in the facts.
The ONLY problems are the rules listed under "Rules that stopped the invoice". Never describe
anything else as a problem. Write amounts exactly as given (with ₹). No markdown, no bullet points.

FACTS:
"""


def template_explanation(f: Facts) -> str:
    if not f.extracted:
        label = {"approve": "Approved", "reject": "Rejected", "hold": "On hold"}[f.verdict]
        text = f"{label}: " + " ".join(r.message for r in f.reasons[:2])
        return text + (f" Next: {f.next_action}" if f.next_action else "")
    who = f"{f.vendor or 'Unidentified vendor'} invoice {f.invoice_number or '(number not printed)'}"
    amount = f" for {f.total}" if f.total else ""
    if f.verdict == "approve":
        text = f"Approved: {who}{amount} matches {f.po_number} and passed all {f.checks_passed} checks."
        if f.notes:
            text += " Note: " + " ".join(r.message for r in f.notes[:2])
        return text
    label = "Rejected" if f.verdict == "reject" else "On hold"
    text = f"{label}: {who}{amount}. " + " ".join(r.message for r in f.reasons[:3])
    if len(f.reasons) > 3:
        text += f" (+{len(f.reasons) - 3} more issue(s) in the trail.)"
    if f.next_action:
        text += f" Next: {f.next_action}"
    return text


def vet_draft(draft: str, fact_text: str) -> str | None:
    """Grounding for the explanation: returns why a draft is unusable, or None if it is OK."""
    if not draft or len(draft) > MAX_CHARS:
        return "AI draft was empty or too long"
    invented = sorted(str(n) for n in numbers_in_text(draft) - numbers_in_text(fact_text))
    if invented:
        return f"AI draft contained numbers not in the facts ({', '.join(invented[:3])})"
    return None


@dataclass
class Explanation:
    text: str
    source: str  # llm | template
    attempts: list[Attempt]
    rejected_reason: str | None = None  # why an AI draft was discarded, if it was


def explain(facts: Facts, prefer_model: str | None = None) -> Explanation:
    """prefer_model: the model that just succeeded in S2 is tried first (it is evidently available)."""
    if not facts.extracted:
        # Nothing was read, so there is nothing for the AI to add; the template is exact.
        return Explanation(template_explanation(facts), "template", [])
    fact_text = facts.as_text()
    attempts: list[Attempt] = []
    rejected_reason = None
    try:
        client = _client(get_policy().ai.explanation_timeout_s)
    except Exception as exc:  # e.g. no API key configured
        return Explanation(template_explanation(facts), "template", [], f"AI unavailable ({type(exc).__name__})")
    chain = model_chain()
    if prefer_model in chain:
        chain = [prefer_model] + [m for m in chain if m != prefer_model]
    for model in chain[:2]:
        started = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model, contents=PROMPT + fact_text,
                config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=300),
            )
            draft = (response.text or "").strip()
            attempts.append(Attempt(model, True, int((time.perf_counter() - started) * 1000)))
            rejected_reason = vet_draft(draft, fact_text)
            if rejected_reason is None:
                return Explanation(draft, "llm", attempts)
            break  # a bad draft is not retried on another model: use the template
        except Exception as exc:
            attempts.append(Attempt(model, False, int((time.perf_counter() - started) * 1000), _describe_error(exc)))
    return Explanation(template_explanation(facts), "template", attempts, rejected_reason)
