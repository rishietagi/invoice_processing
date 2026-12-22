# LOG: Session Handoff

> **Read this first in any new conversation.** It's enough to resume without the old chat.
> Then read, in order: `PLAN.md` (progress) → `DECISIONS.md` (what's decided and why) → `ASSUMPTIONS.md` → `PROCESS_MAP.md`.
> The brief is `asa-case-study (1).pdf` (Zamp AI Solutions Associate case study; we chose **PS-1: invoice PDF → PO decision**).

---

## Current state (overwrite this section each step)
- **Phase:** 1 complete (interview prep done, feedback given). Starting Phase 2.
- **Phase 2:** decisions written up. Waiting on Rishi's answers to the Phase 2 interview questions.
  - **Edge-case set (D-008, confirmed):** EC-A disguised duplicate, EC-C PO overrun across split invoices, EC-D scanned invoice with no PO number (Hold + suggested PO), EC-E bank details changed. The happy path includes a 1%-over line that still approves.
  - **Rules recorded as defaults (Rishi didn't object):** D-009 duplicates, D-010 tolerance, D-011 line matching, D-012 ledger, D-013 bank check, D-014 no-PO handling, D-015 India locale.
  - The edge-case table is in PROCESS_MAP.md §7.
- **Phase 2 interview prep is done.** Feedback given:
  - Q1: only EC-D is a messy input; A, C and E are controls. Frame the set by money leak and by layer. Currency and tax are covered by rules; the 2%/₹500 tolerance is a separate rule.
  - Q2: don't cite GRN (we're 2-way). The real answer is *authorisation* (the PO is the spending approval), plus the cascade risk of a wrong PO, plus "No PO, no pay" keeping vendors disciplined.
- **Next action:** **Phase 3: Architecture & stack**: backend (FastAPI vs Next API routes), DB (Postgres vs SQLite vs DuckDB), streaming (SSE vs polling), deployment. Claude also verifies current Gemini model IDs and the structured-output API from Google's docs.
- **Open questions waiting on Rishi:** Phase 2 interview answers. Is an approval-limit rule wanted? (Currently parked, A-16.)
- **Phase 2 interview questions:**
  - Q1: "Why these four edge cases and not, say, currency mismatch or tax errors?"
  - Q2: "Your system is 95% sure which PO a no-PO invoice belongs to. Why not just approve it?"
- **Interview-prep notes:**
  - Q1: Rishi has the core idea (rules set by humans approve, not AI). Strengthen it with "management by exception" and the evidence trail.
  - Q2: the missing term was **GRN (Goods Receipt Note)**. The gap is paying for goods not yet or not fully received; the mitigation is the PO balance cap plus 3-way matching as the next step.
- **Code status:** No application code yet.
- **How to run locally:** n/a yet.

## Working rules (standing)
- **How we work:**
  - Explain before building.
  - Give 2–3 options with trade-offs and a recommendation, then **wait for Rishi's call**.
  - Work in small steps, with a recap after each, framed for a finance buyer.
  - Ask 1–2 interview questions at the end of each phase.
- **Core principle:** the LLM only extracts data and writes explanations; deterministic rules make every decision. Fail closed to Hold.
- **No git commands.** No `init`, `add`, `commit` or `push`. Rishi handles all git.
- **Keep updated:**
  - `DECISIONS.md` and `ASSUMPTIONS.md` as decisions are made
  - `PLAN.md` for progress
  - this `LOG.md` at the end of every step
- **Stack fixed so far:**
  - Next.js + TypeScript + Tailwind + shadcn/ui frontend. Use Claude's frontend skills.
  - Gemini as the LLM (`GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`, server-side only).
- **Don't over-engineer.** Be honest about limitations.

## Decisions so far (details in DECISIONS.md)
- D-001: 2-way match + PO balance tracking
- D-002: Approve / Hold / Reject (Reject only when certain)
- D-003: Collect all exceptions, don't short-circuit
- D-004: Human resolve of Holds (lightweight, stretch for Day 5–6)
- D-005: Fail closed
- D-006: Next.js + TS + Tailwind + shadcn/ui
- D-007: Gemini, with native PDF/image input; model configurable
- **Open for Phase 3:** backend (FastAPI vs Next API routes), DB (Postgres vs SQLite vs DuckDB), streaming (SSE vs polling), deployment.

- D-008 to D-015: edge-case set and its rules (see Current state above)

## Phase 1 interview prep (done)
- Q1, auto-approve: the answer is "humans approve in advance by writing the rules", plus "management by exception" and the audit trail.
- Q2, 2-way gap: GRN = Goods Receipt Note. The risk is paying for goods not received; exposure is capped by the PO balance. 3-way is the next step, and 2-way is standard for services.

---

## Session history (append-only)

### 2026-12-22, Session 1
- Read the brief. Summarised PS-1 and listed 16 ambiguities with defaults.
- Rishi confirmed D-001 to D-004 and fixed the frontend stack (D-006) and Gemini (D-007).
- Created: `.gitignore`, `.env.example`, `PROCESS_MAP.md`, `ASSUMPTIONS.md`, `DECISIONS.md`, `PLAN.md`, `LOG.md`.
- Reminder for Rishi: email the hiring coordinator with the subject "ASA Case Study — Rishi — PS-1" (Day 1 requirement).
