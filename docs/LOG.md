# LOG: Session Handoff

> **Read this first in any new conversation.** It's enough to resume without the old chat.
> All docs are in `docs/`. After this file, read `PLAN.md` (progress) → `DECISIONS.md` (what's decided and why) → `ASSUMPTIONS.md` → `PROCESS_MAP.md` → `DATA_MODEL.md`. `INTERVIEW_PREP.md` holds Rishi's revision notes.
> The brief is `docs/asa-case-study (1).pdf`: the Zamp AI Solutions Associate case study. We chose **PS-1: invoice PDF → PO decision**.

---

## Current state (overwrite this section each step)
- **Date:** 2026-12-22 (Day 1 of 7, ahead of plan).
- **Phases 1–4 are complete**, including interview prep: process map, edge cases, stack, data model.
- **Day 2 build, step by step:**
  1. ✅ **Scaffold.**
     - `backend/` is FastAPI on Python 3.14 in `backend/.venv`; `/health` and `/health/db` work, and CORS is OK.
     - `frontend/` is Next.js 16.5 + Tailwind 4, with a placeholder setup-check page; tsc and lint pass.
     - shadcn/ui setup is **deferred to Phase 7**, because its init asks for a component base and visual preset, which is the design direction we agree then.
  2. ✅ **Gemini smoke test run** (key saved at 20:33).
     - **Test:** one clean text PDF, sent as PDF bytes with a JSON schema.
     - **Results:**
       | Model | Result |
       |---|---|
       | gemini-3.8-flash | **503 "high demand"** |
       | gemini-3.6-flash | correct in 80 s, then errored on rerun |
       | gemini-3.7-flash | hung > 200 s |
       | **gemini-3.5-flash-lite** | **correct, 8 s, then 2.6 s** |
       | **gemini-3.1-flash-lite** | **correct, 3.8 s** |
     - **Chosen (D-027):** primary `gemini-3.5-flash-lite`, fallback `gemini-3.1-flash-lite`. Both are written to `.env`, and the settings load OK.
     - **Caveat:** only tested on a clean text PDF. Re-test on scanned invoices before locking it in.
     - **Phase 5 must-haves learned here:**
       - an explicit per-call timeout (`HttpOptions`)
       - our own retry policy (primary once → fallback once → Hold), because the SDK's hidden internal retries can hang for minutes, longer than Vercel's 300 s budget
       - money fields extracted as strings, then converted to `Decimal`
  3. ✅ **DB setup + seed.**
     - The schema on Neon is created: 10 tables + the `po_line_balances` view + triggers.
     - Seeded: 7 vendors, 8 GSTINs, 9 POs, 13 PO lines.
     - Verified (in a rolled-back transaction):
       - the verdict can't be changed once set
       - ledger rows can't be edited or deleted
       - the same invoice can't post twice
       - the balance view draws down correctly
  4. ⏸ **Skeleton deploy: moved to Phase 8** at Rishi's request (risk noted in PLAN.md).
- **Phase 5 (happy path), done in 4 steps with a check-in after each.** D-029: rules are Python functions, thresholds live in `backend/app/policy.toml`.
  - ✅ **5.1 Reading (S0–S2)**
    - Code:
      - `app/extraction/pdf_reader.py`: intake hash/size/magic checks, plus pdfplumber read and scan detection
      - `app/extraction/schema.py`: the extraction contract + prompt
      - `app/extraction/gemini_client.py`: timeout, SDK retries off, primary → fallback → None
      - `app/policy.py` + `policy.toml`
      - Test-data renderer `scripts/invoice_pdf.py` + `scripts/make_samples.py` → `samples/01_happy_path_apex_INV-0042.pdf`
      - Dev tool `scripts/try_reading.py`
    - Verified:
      - the happy path extracts every field correctly in about 7.5 s; nulls are left where nothing is printed
      - both models failing → Hold
      - a non-PDF is stopped at intake
  - ✅ **5.2 Checking + deciding (S3–S8)**
    - Code is in `app/rules/`: `parsing`, `context` (pure data snapshots), `results`, `s3_validate`, `s4_vendor`, `s5_duplicates`, `s6_po`, `s7_reconcile`, `s8_decide`, `engine`.
    - **67 pytest tests pass.** They use the same seed CSVs and the real Gemini output from 5.1, with no DB or AI.
    - The happy path → **APPROVE**: 21 checks passed, and the pens are shown as "+1%, ₹60 within the ₹120 limit".
    - Rule refinements are recorded in **D-030** (needs Rishi's OK). Highlight: grounding caught Gemini *computing* an unprinted GST total. Save this for INTERVIEW_PREP at the end of Phase 5.
    - Dev helper: `tests/conftest.py::happy_extraction()`.
  - ⏭ **5.3 Running + recording (S9–S10, API, SSE)**:
    - pipeline runner, which saves each stage before streaming it
    - DB loaders for the master-data and prior-invoice snapshots
    - S9 explanation (AI, with template fallback)
    - S10 ledger posting with `FOR UPDATE`
    - endpoints: `POST /runs`, `GET /runs/{id}/events` (SSE), `GET /runs`, `GET /runs/{id}`
    - the D-028 concurrency test
  - 5.4 End to end → Approve
- **Open questions waiting on Rishi:**
  - Confirm the D-030 rule refinements, then give the go-ahead for 5.3.
  - Is an approval-limit rule wanted? (Currently parked, A-16.)
- **Done:**
  - The PS-1 email has been sent (Rishi confirmed). What's left to submit is only **the live link + the demo video**.
  - The race condition becomes a test + talking point (D-028).

## How to run locally
```bash
# Backend (from backend/)
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt   # first time only
.venv/Scripts/python -m scripts.setup_db            # create tables + seed (add --reset to wipe ALL data)
.venv/Scripts/python -m scripts.gemini_smoke_test --list
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000

# Frontend (from frontend/)
npm install            # first time only
npm run dev            # http://localhost:3000 (reads NEXT_PUBLIC_API_URL from frontend/.env.local)
```
Secrets are in the repo-root `.env`, which is gitignored; `.env.example` is the template. **Never print `.env` values.**

## Repo layout
- `backend/`
  - `app/`: `main.py`, `config.py`, `db.py`, `models.py`, `validators.py` (GSTIN check digit, IFSC)
  - `scripts/`: `setup_db.py`, `gemini_smoke_test.py`
- `frontend/`: Next.js app. Its `AGENTS.md` says: read `node_modules/next/dist/docs/` before writing Next code, because v16 has breaking changes.
- `data/`: seed CSVs for vendors, GSTINs, POs and PO lines. The buyer is the fictional Meridian Retail Pvt Ltd, Karnataka.
- `docs/`: all planning docs + the brief.

## Working rules (standing)
- **How we work:**
  - Explain before building.
  - Give 2–3 options with trade-offs and a recommendation, then **wait for Rishi's call**.
  - Work in small steps, with a recap after each, framed for a finance buyer.
  - Ask 1–2 interview questions at the end of each phase, then add them to `INTERVIEW_PREP.md` (question, model answer, why it works, traps).
- **Core principle:** the LLM only extracts data and writes explanations; deterministic rules make every decision. Fail closed to Hold.
- **No git commands.** No `init`, `add`, `commit` or `push`. Rishi handles all git.
- **Keep updated:** `DECISIONS.md` and `ASSUMPTIONS.md` as decisions are made, `PLAN.md` for progress, and this file at the end of every step.
- **Don't over-engineer.** Be honest about limitations.

## Decision index (details in DECISIONS.md)
- D-001 2-way match + PO balance
- D-002 Approve/Hold/Reject
- D-003 collect all exceptions
- D-004 human resolve of Holds
- D-005 fail closed
- D-006 Next.js/TS/Tailwind/shadcn
- D-007 Gemini
- D-008 edge-case set: EC-A duplicate, EC-C PO overrun, EC-D scan with no PO, EC-E bank change; the happy path includes a 1%-over line
- D-009 duplicate rules
- D-010 tolerance: min(2%, ₹500); ≤10% under = info
- D-011 line-matching cascade
- D-012 ledger behaviour
- D-013 bank check
- D-014 no-PO → Hold + suggest
- D-015 India/INR/GST
- D-016 FastAPI
- D-017 SSE backed by the DB
- D-018 Neon Postgres
- D-019 Gemini reads every PDF + pdfplumber grounds the values
- D-020 Vercel-only hosting
- D-021 append-only ledger
- D-022 key columns + JSON
- D-023 immutable system verdict
- D-024 SQLAlchemy 2.0
- D-025 data defaults (+ DB triggers)
- D-026 deploy moved to Phase 8

---

## Session history (append-only)

### 2026-12-22, Session 1
- Read the brief and wrote up Phases 1–4.
- Rishi confirmed every decision: D-001 to D-004, D-006 to D-008 and D-016 to D-024. D-009 to D-015 were accepted as defaults.
- Interview prep for Phases 1–4 is in INTERVIEW_PREP.md. Rishi's weak spots so far:
  - he confused GRN with GST
  - he mis-categorised the edge cases (only EC-D is a messy input)
  - he thought text PDFs are sent to Gemini as text (no: the text layer is used for verification)
  - he didn't know the DB-constraint / race-condition answer
- Rishi moved all docs and the brief into `docs/` and initialised git himself.
- Day 2 build started early: scaffold ✅, DB ✅, Gemini ⏳ (key not saved).
- Rishi suggested the race condition as an edge case. Claude's view:
  - It's realistic: a vendor emails the invoice to both AP and the buyer, and both forward it.
  - But it's poor as a live demo: it needs two perfectly simultaneous uploads, it's invisible to a buyer, and there's a risk of flakiness live.
  - It would also be a 5th case, beyond the brief's 2–4.
  - Recommendation: an automated concurrency test + an interview talking point, optionally shown as a sub-variant of EC-A. Waiting on Rishi's call.
- Neon credentials were pasted in chat. Suggested Rishi rotate the Neon password before sharing the repo or demo.
