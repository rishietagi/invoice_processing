# Decisions

Each entry gives the options considered, what we chose, why, and the trade-off we accepted.
Rishi makes every call. This file is the defence script for the interview.

---

## D-001: Match type: 2-way + PO balance tracking
*Date: 2026-12-22 · Phase 1 · Decided by Rishi*

**Options**
1. **2-way + PO balance:** invoice ↔ PO, and track how much of each PO line is already invoiced.
2. **3-way:** invoice ↔ PO ↔ goods receipt (proof of delivery).
3. **Plain 2-way:** each invoice compared to the PO in isolation.

**Chosen:** Option 1.

**Why:** The brief mentions POs, tolerances and split invoices, but no goods receipts. Balance tracking catches the two expensive failures the brief hints at: a vendor billing the same PO twice across split invoices, and billing more than was ordered. It does this without inventing a third dataset in a 7-day build.

**Trade-off accepted:** We can't detect billing for goods that were never delivered. That's the classic reason for 3-way matching, and we name it in the demo as the next step.

---

## D-002: Verdicts: Approve / Hold / Reject
*Date: 2026-12-22 · Phase 1 · Decided by Rishi*

**Options**
1. **Approve / Hold / Reject**, with Reject reserved for certainty.
2. **Approve / Hold only:** the system never rejects.
3. **Three verdicts plus routing to named owners.**

**Chosen:** Option 1.

**Why:** It's clear for a buyer and still safe. Reject applies only when the system is *certain* the invoice must not be paid (exact duplicate, blocked vendor). Putting a confirmed duplicate in a review queue wastes a reviewer's time. Anything uncertain is held for a human.

**Trade-off accepted:** No per-owner routing (clerk vs buyer vs vendor-master team). Each Hold carries a recommended next action instead, which gives most of the value.

---

## D-003: Collect all exceptions (don't short-circuit)
*Date: 2026-12-22 · Phase 1 · Decided by Rishi*

**Options**
1. **Collect all:** run every check that still has its inputs.
2. **Stop at the first failure.**

**Chosen:** Option 1.

**Why:** The reviewer sees every problem in one pass, avoiding the "fix one, re-run, find the next" cycle that AP teams dislike. A check is skipped only when its input is missing (e.g. no vendor identified means no PO lookup), and the trail says why.

**Trade-off accepted:** Slightly more logic, because each check must handle missing upstream inputs gracefully, and the trail is longer.

---

## D-004: Human resolution of Holds: in scope (lightweight, stretch)
*Date: 2026-12-22 · Phase 1 · Decided by Rishi*

**Options**
1. **Lightweight resolve:** Approve/Reject a held run with a mandatory note, stored in the audit trail.
2. **Read-only decisions:** human resolution is named as a next step only.

**Chosen:** Option 1, built Day 5–6 only if the core is on track.

**Why:** It closes the loop: the system holds, a human decides, and both are audited. It's also a strong demo moment for a buyer.

**Trade-off accepted:** About half a day of build. It's the first thing cut if we fall behind.

---

## D-005: Fail closed
*Date: 2026-12-22 · Phase 1 · Core principle (from Rishi's brief to Claude)*

**Statement:** An invoice is approved only when every check has positively passed. Any error, missing input, low-confidence extraction or LLM failure results in Hold, never a silent Approve. The LLM only extracts data and writes explanations; deterministic rules make every decision, and each rule records its name, threshold and actual values.

**Why:** In AP, a wrong approval costs real money (overpayment, duplicate payment, fraud). A wrong Hold costs a few minutes of reviewer time. The asymmetry decides it.

**Trade-off accepted:** More Holds than a "smarter" LLM-led system might produce. We accept a lower automation rate in return for zero unexplained approvals.

---

## D-006: Frontend: Next.js + TypeScript + Tailwind CSS + shadcn/ui
*Date: 2026-12-22 · Phase 1 · Decided by Rishi*

**Why:** The brief grades the UI explicitly: a live run view plus a history dashboard. This stack gives polished, accessible components quickly and is widely understood. Claude's frontend skills (`frontend-design`, `ui-styling`, `ui-ux-pro-max`, `dataviz`) will guide the visual direction. Palette, type and density are agreed with Rishi in Phase 7.

**Trade-off accepted:** A second language and runtime if the backend is Python (decided in Phase 3).

---

## D-007: LLM: Google Gemini, with native PDF/image input
*Date: 2026-12-22 · Phase 1 · Decided by Rishi (provider); design implications to be confirmed in Phase 3*

**Configuration:**
- `GEMINI_API_KEY` is server-side only (see `.env.example`).
- `GEMINI_MODEL` is configurable, so the model can change without code edits.
- Exact model IDs and the structured-output API are to be verified against Google's docs in Phase 3.

**Design implication:** Gemini reads PDFs and images natively, so scanned invoices go through the same extraction call as text PDFs, with no separate OCR stage. Structured JSON output (a response schema) enforces the extraction contract. Text PDFs also get a local text pass (e.g. pdfplumber) to ground-check that extracted values really appear in the document.

**Trade-off accepted:**
- For scans we can't ground-check against a text layer, so we rely on confidence plus arithmetic checks.
- We depend on one external API. If it is down, runs fail closed to Hold.

---

## Open: to decide in Phase 3
- Backend: FastAPI (Python) vs Next.js API routes
- Live stage streaming: SSE vs polling
- Database: Postgres (hosted) vs SQLite vs DuckDB
- Deployment topology
