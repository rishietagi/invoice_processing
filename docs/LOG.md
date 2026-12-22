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
  - ✅ **5.3 Running + recording**
    - Code:
      - `app/pipeline.py`: S0–S10; run lock; execute/replay/tail; saved before streamed; fail closed on any error
      - `app/repository.py`: DB → rule snapshots
      - `app/explain.py`: S9, grounded numbers, template fallback, sticky model
      - `app/api.py`:
        - `POST /runs` (multipart `file`)
        - `GET /runs/{id}/events` (SSE events: init / stage / complete / error)
        - `GET /runs?outcome=&verdict=&q=`
        - `GET /runs/{id}`
        - `GET /runs/{id}/file`
    - Live-verified over HTTP:
      - RUN-0002 happy path → **APPROVE**. The primary model returned 503 and the fallback read the invoice. The AI explanation passed grounding, and the ledger drew PO-4471 to 0 open.
      - RUN-0003, the identical file → **REJECT** at S0 (DUP-FILE).
      - RUN-0004, a temp INV-0043 for 10 more reams → **HOLD** (LEDGER-OVERRUN).
      - Replay of RUN-0002 is instant.
    - Tests: **72 fast tests pass**, plus the **D-028 race test passes on real Postgres** (one Approve, one LEDGER-CHANGED). Run it with `RUN_DB_TESTS=1 .venv/Scripts/python -m pytest tests/test_concurrency.py -s`.
    - Mechanics in **D-031**: S8 commits verdict + ledger atomically, the explanation is grounded, a sticky model, fewer DB round trips.
    - **The dev DB contains test runs 2–4. Reset before any demo:** `.venv/Scripts/python -m scripts.setup_db --reset`
  - ✅ **5.4 done.**
    - DB reset → **RUN-0001** happy path → **APPROVE** in 37.8 s locally. The primary returned 503 again; the fallback extracted.
    - The ledger posted 3 entries (200 / 50 / 20). The bank is masked as ••••3321. `GET /runs` and `GET /runs/1` return correct data.
    - Stage *compute* time: S0–S7 take 0–33 ms each, S2 (AI) 6.3 s, S8 (lock + commit) 2.7 s, S9 (AI) 2.6 s. The rest of the wall time is India → US-East DB round trips.
  - **PHASE 5 COMPLETE.** D-031 was accepted (Rishi said "start with 5.4"). The Phase 5 interview questions have been asked (see INTERVIEW_PREP; answers pending). Build stories were added to INTERVIEW_PREP.
- **Phase 5 interview prep is done.**
  - Q1 was good.
  - Rishi pushed back on the ops-contingency question (Q2), and a one-liner was added instead.
  - **Keep future interview questions on design judgment and the business case, not ops contingencies.**
- **Phase 6, part 1 DONE (EC-A + EC-C together, at Rishi's request; D-032):**
  - PO-4471 is now 500 / 100 / 40.
  - New rules: DUP-SUSPECT, DUP-PERIOD, DUP-PERIOD-MISSING.
  - Samples 02–05 are in `samples/` (`make_samples.py`; **run in file order on a reset DB**).
  - **85 tests pass**, with `tests/test_edge_cases.py` using the real sample text.
  - Live: after a reset, 01→05 gave RUN-0001 APPROVE, 0002 REJECT (DUP-EXACT), 0003 HOLD (DUP-SUSPECT), 0004 APPROVE, 0005 HOLD (LEDGER-OVERRUN). All as intended.
  - After the live run: the LEDGER-OVERRUN message now states the open quantity, and notes go to the explanation only on approvals. Not re-run live; tests pass.
  - **The DB currently holds RUN-0001..0005 from this run.**
- **PHASE 6 COMPLETE (D-032, D-033).**
  - EC-D: PO suggestions + a real image-only scan sample. The lite model read the scan 100% correctly, so the D-027 caveat is closed.
  - EC-E: BANK-MISMATCH. Also a live-found fix for TAX-RATE on CGST/SGST half rates.
  - **95 tests pass.**
  - **Final live demo-order run (DB reset, then samples 01→07):**
    | Run | Verdict | Stopped by |
    |---|---|---|
    | RUN-0001 | APPROVE | — |
    | RUN-0002 | REJECT | DUP-EXACT |
    | RUN-0003 | HOLD | DUP-SUSPECT |
    | RUN-0004 | APPROVE | — |
    | RUN-0005 | HOLD | LEDGER-OVERRUN |
    | RUN-0006 | HOLD | PO-MISSING → PO-4474 |
    | RUN-0007 | HOLD | BANK-MISMATCH |

    **Each sample is stopped by exactly one intended rule.** The fallback model was used 3 of 7 times, and all explanations came from the AI and passed grounding.
  - **The DB currently holds that clean demo run.**
  - Rehearsal tool: `python -m scripts.setup_db --reset && python -m scripts.run_samples`
- **PHASE 7 (UI), chunk 1 DONE (D-034, "Stamp & ledger"):**
  - Backend:
    - `/samples` (+ `samples/manifest.json` from `make_samples`)
    - `/samples/{file}/runs`, `/stats`, `/runs/{id}/review` (`app/review.py`)
    - `/runs/{id}/preview.png`
    - `app/ledger.py`, shared with the pipeline
  - Frontend:
    - tokens in `globals.css`, Plex fonts in `layout.tsx`, `components/site-header.tsx` (Suspense)
    - `lib/api.ts` (types, `rupees()` in Indian format, `humanize()`, rule labels)
    - `app/page.tsx` (upload + sample picker)
    - `app/runs/[id]/{page,run-view}.tsx`
    - `components/{stamp,stage-list,invoice-read,review-panel,linkified}.tsx`
    - `hooks/use-run-stream.ts`
  - tsc + lint clean; 95 backend tests pass.
  - Screenshots are checked with dev-only Playwright + system Edge. The script is in the session scratchpad. **Use `MSYS_NO_PATHCONV=1` in Git Bash.**
  - **The DB currently has reviews applied** (RUN-0006 confirmed PO-4474 and approved; RUN-0007 approved by "Priya"). **Reset before the demo.**
  - Dev servers: `uvicorn app.main:app --port 8000` (backend), `npm run dev` (frontend :3000).
- **PHASE 7 chunk 2 DONE:**
  - `app/history/page.tsx`: review queue tabs, stat tiles, reasons bars, search, run table.
  - `components/outcome-tag.tsx`.
  - Status colours re-validated with the dataviz script (see D-034).
  - Rishi created RUN-0008 himself from the sample picker (sample 02 → REJECT: DUP-EXACT vs RUN-0001 + DUP-SUSPECT vs RUN-0003, which is correct). This proves the browser → pipeline path works live.
  - **PHASE 7 COMPLETE** apart from the interview prep. The Phase 7 questions have been asked.
- **Redesign pass DONE (D-034 addendum):**
  - App name **Invoice Processor** (renamed from "Countersign" at Rishi's request, 23 Dec); fonts Newsreader + Manrope.
  - Audit-trail stages with AI tags, timings and evidence visuals (`components/stage-evidence.tsx`).
  - Serif verdict + facts strip; home hero + illustration + perforated sample slips.
  - tsc + lint clean. Screenshots were checked at desktop and phone widths.
  - The Phase 7 interview questions are still unanswered (in INTERVIEW_PREP); optional.
  - 23 Dec, Rishi's feedback:
    - Mini stamps on the sample slips were replaced with plain tinted tags ("Expected: On hold").
    - The header logomark was removed. The header now just reads "Invoice Processor"; no product branding or taglines.
    - The hero illustration (stamped sheets) was removed at Rishi's request; the upload tray now sits in the hero's right column.
    - **Fresh samples 08–10 added** (independent of the 01→07 sequence):
      - 08: a scanned, classic-layout Kaveri invoice on PO-4475 → APPROVE
      - 09: a classic-layout Sunrise monthly housekeeping invoice on recurring PO-4473 with service period → APPROVE
      - 10: blocked vendor Zenith on PO-4478 → REJECT

      A second invoice layout ("classic") was added in `scripts/invoice_pdf.py`: Times letterhead, "Bill No." / "Your Order Ref.", dates like "05 Dec 2026", no item codes. **98 tests pass.**

      Verified live as RUN-0011/12/13, with all verdicts correct. Re-running an approved sample is (correctly) rejected as a duplicate, so **reset the DB for a fresh test**.
    - **History has an Invoices / Purchase orders switch.**
      - Backend: `GET /pos` returns each PO with its vendor, status, buyer and lines, with ordered / billed / open amounts from the ledger view and draw-downs linked to runs.
      - Frontend: `components/purchase-orders.tsx`, an expandable PO table with usage bars, "Billed by RUN-xxxx" links, a vendor-blocked flag, and "–" as the open amount for closed POs.
    - **Fixed: the home page was stuck on "Uploading…" after navigating back.** Next.js 16 keeps page state on back/forward navigation, so `busy` is now cleared inside a `useTransition` together with `router.push`.
    - The dev backend now runs with `--reload` (background task). uvicorn's reloader can stall on Windows; if a new route 404s, restart the task.
    - **23 Dec: DB fully reset at Rishi's request** ("delete the checks, I want to use it in the demo"). 0 runs; masters intact. **Don't run samples against the DB without asking. Rishi wants it clean for the demo.**
    - **Home page "Edge cases it handles" section:** the 4 chosen edge cases, each with its money risk, the system's behaviour, the expected verdict, and test files (Download PDF + Run it), plus dependency notes ("Run invoice 1 first").
      - Backend `GET /samples/{file}` serves the PDF as a download (manifest-listed files only).
    - **Fixed: a reviewed invoice flashed "On hold" before "Approved by Priya".**
      - The run view now loads `/runs/{id}` on mount (in parallel with the SSE replay), and shows the verdict only when that record is complete.
      - The system's hold is worded as history: "The system had put it on hold: …".
      - Verified by sampling the heading every 100 ms: only the final verdict ever appears.
    - **All stamps removed (Rishi's request), including the invoice-preview stamp.** `components/stamp.tsx`, its CSS and the Barlow font were deleted. The verdict appears only in the right-hand verdict block. **Don't reintroduce stamp visuals.**
- **Next: Phase 8: deploy to Vercel (two projects) + Neon.** Known prep:
  - samples must be bundled with the backend (`SAMPLES_DIR`)
  - pin requirements
  - `FRONTEND_ORIGIN` / `NEXT_PUBLIC_API_URL` env vars
  - verify SSE streaming through Vercel and measure timing next to Neon
  - reset the DB, then run 01→07
  - Rishi handles git pushes.
- **Earlier notes:**
  1. Phase 6 interview prep is done. Rishi answered EC-D for the EC-E question; the model answers are in INTERVIEW_PREP. Weak spots to drill: telling the edge cases apart, and "duplicates are usually re-dated".
  2. **Phase 7: UI** (Next.js 16 + Tailwind + shadcn; load the frontend-design / ui-styling / ui-ux-pro-max / dataviz skills first; agree the visual direction with Rishi).
     - Live run view: the 11 stages streaming over SSE, with rules, evidence and the verdict card.
     - Dashboard: history, filters, counts and value by outcome, top hold reasons.
     - Run detail: invoice, PDF, trail, ledger.
     - Sample picker (A-05). Note: the samples need to be bundled with or served by the backend for the deploy.
     - D-004 resolve action if on track. EC-D confirm-PO → re-check.
  3. Old Phase 6 notes, kept for history:
     - **EC-D:** scanned invoice with no PO number. Build an image-only PDF sample + ranked PO suggestions, and **re-test the lite models on a scan (D-027 caveat)**.
     - **EC-E:** bank details changed. Add BANK-MISMATCH + sample.
  3. **The DB now holds RUN-0001 (approved).** PO-4471 is fully consumed. Reset before the demo.
  - 5.4 End to end → Approve
- **Open questions waiting on Rishi:**
  - D-030 confirmed. D-031 is flagged and needs his OK. Go-ahead to reset the dev DB for the clean 5.4 run.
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
