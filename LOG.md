# LOG: Session Handoff

> **Read this first in any new conversation.** It's enough to resume without the old chat.
> Then read, in order: `PLAN.md` (progress) → `DECISIONS.md` (what's decided and why) → `ASSUMPTIONS.md` → `PROCESS_MAP.md`.
> The brief is `asa-case-study (1).pdf` (Zamp AI Solutions Associate case study; we chose **PS-1: invoice PDF → PO decision**).

---

## Current state (overwrite this section each step)
- **Phase:** 3 (Architecture & stack). Phases 1–2 are complete, including interview prep.
- **Phase 2 summary:**
  - **Edge-case set (D-008, confirmed):** EC-A disguised duplicate, EC-C PO overrun across split invoices, EC-D scanned invoice with no PO number (Hold + suggested PO), EC-E bank details changed. The happy path includes a 1%-over line that still approves.
  - **Rules recorded as defaults (Rishi didn't object):** D-009 duplicates, D-010 tolerance, D-011 line matching, D-012 ledger, D-013 bank check, D-014 no-PO handling, D-015 India locale.
  - The edge-case table is in PROCESS_MAP.md §7.
- **Phase 2 interview prep is done.** Feedback given:
  - Q1: only EC-D is a messy input; A, C and E are controls. Frame the set by money leak and by layer. Currency and tax are covered by rules; the 2%/₹500 tolerance is a separate rule.
  - Q2: don't cite GRN (we're 2-way). The real answer is *authorisation* (the PO is the spending approval), plus the cascade risk of a wrong PO, plus "No PO, no pay" keeping vendors disciplined.
- **Phase 3 DECIDED (all confirmed by Rishi):**
  - D-016 FastAPI
  - D-017 SSE backed by the DB
  - D-018 Neon Postgres
  - D-019 extraction option A
  - D-020 Vercel-only hosting (two projects) + Neon, all free
  
  `.env.example` was updated with `GEMINI_FALLBACK_MODEL`, `DATABASE_URL`, `FRONTEND_ORIGIN` and `NEXT_PUBLIC_API_URL`.
- **Phase 3 interview prep is done.** Feedback given:
  - Q1: under D-019 text PDFs are *not* sent to Gemini as text. pdfplumber text **verifies** Gemini's values (grounding). Scans are caught by arithmetic checks + PO tolerance. Rishi's idea of a second Gemini pass with the PO as context was **rejected**: it biases the model toward the PO and would hide genuine overbilling. A *blind* second read is OK but optional and costs free-tier quota (parked idea). Editing amounts: AP never edits the payable amount, it asks for a corrected invoice or credit note. Correcting a *misread field* and re-running the rules is a parked idea.
  - Q2: the key concept is a **queue + worker** (decouple from the browser) and email intake. Volume (hundreds/month) is small. Also ERP integration, auth/roles and a paid LLM tier. Docker/containers are packaging, not the answer itself.
- **Phase 4 (Data model): proposal presented 22 Dec. Waiting on Rishi's 4 calls.**
  - **Proposed tables:**
    - Masters: vendors, vendor_gstins, purchase_orders, po_lines
    - Per run: runs, invoices, stage_results, rule_results, review_actions
    - Shared: ledger_entries
  - **Calls, with Claude's recommendations:**
    1. Ledger: append-only entries vs a counter column → recommend **append-only**
    2. Invoice data: key columns + JSON vs fully normalised vs all JSON → recommend **key columns + JSON**
    3. Verdict: immutable system verdict + a separate final outcome vs one status column → recommend **immutable + separate**
    4. ORM: SQLAlchemy 2.0 vs SQLModel vs raw SQL → recommend **SQLAlchemy 2.0**
  - **Defaults (no call needed):**
    - Money stored as NUMERIC(14,2), never float
    - rule_results in its own table
    - Serial run IDs shown as RUN-0001
    - Reviewer types their name (no login)
    - Partial unique index as a DB backstop against approving the same invoice twice
    - Neon pooled connection string
    - `SELECT … FOR UPDATE` on PO lines when posting to the ledger
- **After the calls:** write DATA_MODEL.md + D-021..., then Day 2: Gemini smoke test (models.list), seed data, skeleton deploy.
- **Phase 3 interview questions:**
  - Q1: "What happens if Gemini misreads ₹1,18,000 as ₹1,81,000?"
  - Q2: "You're on serverless with a 300 s limit and no background workers. What changes when this runs for a real company?"
- **History of the Phase 3 discussion:**
  - **Confirmed:** D-016 FastAPI, D-017 SSE, D-018 Postgres.
  - **Hosting:** Rishi wants it **free** and prefers Vercel. Claude now recommends **Vercel-only**: two Vercel projects (Next.js + FastAPI, which Vercel supports natively) + Neon. Hobby functions run up to 300 s and streaming is on by default. Constraints: no background workers, so the pipeline runs inside the streaming request and resumes from the DB if the browser disconnects; request bodies are capped at ~4.5 MB, so uploads are capped at 4 MB.
  - **Extraction:** Rishi asked whether a fixed schema rejects weird invoices, and whether to use pdfplumber + Gemini. Claude explained that the schema fixes the output, not the input layout: missing fields come back as null, and the invoice goes to Hold. The recommended Option A already *is* pdfplumber + Gemini. Waiting on his pick of A, B or C.
  - **Gemini:** free tier only (Rishi wants free). Mitigations: a fallback model and a backup demo video.
- **Claude's original Phase 3 recommendations (superseded where noted above):**
  - **Backend:** FastAPI.
  - **Live updates:** SSE, with stages stored in the DB so a page refresh catches up.
  - **DB:** hosted Postgres (Neon). Invoice PDFs stored in the DB as binary (bytea), and row locks on the PO ledger.
  - **Extraction:** Gemini multimodal + pdfplumber for grounding. Field confidence comes from deterministic signals (grounding, arithmetic, GSTIN checksum/IFSC format); the model's self-rating is the weakest signal.
  - **Deploy:** Vercel (frontend) + Render (API) + Neon (DB). Render's free tier sleeps after 15 min with a ~1 min wake-up, so use a paid Starter plan for the review window, or a keep-alive ping plus a "waking up" UI state.
  - **Gemini:** search results give inconsistent model IDs, so confirm with `models.list` using Rishi's key on Day 2. Add a `GEMINI_FALLBACK_MODEL`. The free tier is "best effort / unstable" per Google staff, so consider enabling billing for the demo.
- **Next action after the Phase 3 calls:** write D-016+ in DECISIONS.md, update PLAN.md, and ask the Phase 3 interview questions. Then **Phase 4: Data model**.
- **Open questions waiting on Rishi:**
  - The Phase 3 calls: backend, live updates, DB, deployment and paid vs free hosting, and Gemini billing.
  - Is an approval-limit rule wanted? (Currently parked, A-16.)
- **Interview-prep notes, Phase 1:**
  - Auto-approve: the rules humans write approve, not the AI. Add "management by exception" and the evidence trail.
  - 2-way gap: GRN = Goods Receipt Note. The risk is paying for goods not received; exposure is capped by the PO balance. 3-way is the next step.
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
