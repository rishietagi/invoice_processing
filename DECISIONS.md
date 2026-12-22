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

## D-008: Edge-case set: A, C, E + D (B shown in the happy path)
*Date: 2026-12-22 · Phase 2 · Decided by Rishi*

**Options**
1. A (duplicate), B (tolerance), C (PO overrun), E (bank change): all four are controls applied after extraction.
2. **A, C, E + D (scanned invoice with no PO number).** B's tolerance rule is still built and shown in the happy path.

**Chosen:** Option 2.

| ID | Edge case | Risk it protects | Expected verdict |
|---|---|---|---|
| EC-A | Disguised duplicate | Paying the same invoice twice | Reject (exact) / Hold (suspected) |
| EC-C | Split invoices overrun the PO | Cumulative overbilling | Hold |
| EC-D | Scanned invoice, no PO number | Paying without authorisation ("No PO, no pay") | Hold + suggested PO |
| EC-E | Bank details changed | Vendor impersonation fraud | Hold |
| Happy path | Clean invoice, one line 1% over | n/a (shows the system isn't paranoid) | Approve, "within tolerance" |

**Why:** The brief's longest paragraph is about messy inputs (scans, implied PO references). With D, at least one edge case tests input quality as well as controls. B's rule runs on every invoice anyway, and its best moment, the near-miss approve, fits the happy path.

**Trade-off accepted:** No dedicated over-tolerance demo file. The Hold logic exists, but we don't rehearse it as a headline case. We can keep a spare test file for it.

---

## D-009: Duplicate rules (EC-A)
*Date: 2026-12-22 · Phase 2 · Claude's recommendation, not objected to (default)*

**Vendor identity:**
- The resolved vendor ID comes from S4: GSTIN first, then normalised name/alias. A vendor can have one GSTIN per state.
- **Reject only if the vendor was matched by GSTIN.** A name-only match can only lead to Hold.

**Rules (compared only against invoices that are Approved or Held):**

| Rule | Condition | Verdict |
|---|---|---|
| DUP-FILE | Same file hash as an earlier **Approved** run | Reject (before extraction) |
| DUP-FILE-RETRY | Same file hash as an earlier Held or failed run | Re-process, linked to the earlier run |
| DUP-EXACT | Same vendor (GSTIN) + same normalised invoice number + same total (±₹1) | Reject |
| DUP-NUMBER-CONFLICT | Same vendor + same normalised number, **different** total | Hold ("corrected reissue or number reuse?") |
| DUP-SUSPECT | Same vendor + same total (±₹1) + same PO + invoice dates ≤ 30 days apart, different number; *non-recurring POs only* | Hold, with the earlier invoice side by side |
| DUP-PERIOD | Recurring PO: same vendor + same PO + same service period | Hold |
| DUP-IN-QUEUE | Matches an invoice that is still Held | Hold ("already in review, Run #N") |

Matching a *Rejected* invoice raises no duplicate flag, only a link to the earlier run, because a corrected resubmission is legitimate.

**Normalisation:** uppercase, strip spaces, dashes and slashes, strip leading zeros of numeric runs. Example: "INV-0042" = "INV42".

**Why:** A wrong Reject on a genuine invoice is costly, so Reject requires both certain identity (GSTIN) and agreement on number and total. A plain 30-day amount window would hold every monthly recurring invoice, and the resulting alert fatigue hides real duplicates. Using the service period fixes that.

**Trade-off accepted:** We need an `is_recurring` flag on POs and a service-period field in extraction. Weekly recurring invoices on non-flagged POs may still produce false Holds, which is safe under fail-closed.

---

## D-010: Price tolerance and under-billing
*Date: 2026-12-22 · Phase 2 · Rishi's proposal + Claude's refinement (default)*

- **Overcharge on a line** = (invoice unit price − PO unit price) × invoiced quantity.
- **Hold if the overcharge > min(2% of the PO line value, ₹500)**, i.e. whichever is tighter. Both numbers live in config.
- **Under-billing:** up to 10% under → Approve with an info note. More than 10% under → Hold ("unexpectedly low: wrong item or misread?").
- Totals are compared with the PO's **open** value, not its original total (shared with D-012).

**Why:** This mirrors how ERP tolerance limits commonly work: a percentage limit and an absolute limit, and breaching either blocks. Being strict on big lines is intended: big money gets a human. A large under-variance usually signals an error, not a saving.

**Trade-off accepted:** Lines above ₹25,000 have effectively a ₹500 tolerance, so they get more Holds on big orders.

---

## D-011: Line matching: a deterministic cascade
*Date: 2026-12-22 · Phase 2 · Claude's recommendation (default)*

**Options**
1. Item code only.
2. Fuzzy description match.
3. The LLM proposes the mapping and code confirms it.
4. **Cascade (chosen).**

**The cascade:**
1. Item code, if both sides have it.
2. Otherwise, description similarity ≥ threshold, and it must be the single best candidate.
3. Otherwise the line is **unmatched**, which means Hold.

- Every match records its method, e.g. "matched by description, 91% similar".
- **Bundled invoice** (one line against a multi-line PO): matched on total against the PO's open value, flagged "bundled".

**Why:** The line mapping drives the verdict. Letting the LLM do it would mean the LLM is indirectly deciding, which breaks the core principle.

**Trade-off accepted:** Unusual descriptions with no item code go to Hold instead of being "cleverly" matched.

---

## D-012: PO billing ledger (EC-C)
*Date: 2026-12-22 · Phase 2 · Claude's recommendation (default)*

- The ledger is kept per PO line and tracks **both quantity and value**, because service lines have no meaningful quantity.
- **Open amount** = ordered − billed by **Approved** invoices only.
- Invoice exceeds the open amount → Hold, e.g. "PO-4471 line 1: 100 ordered, 60 billed, this invoice bills 60 → 20 over."
- Held invoices don't reserve anything. Their pending quantities appear as **information** on the ledger ("pending review: 40 units, Run #8").
- **Human approves a Hold:** the ledger check re-runs against the current open amount, then the invoice posts. Any overrun is recorded against the reviewer's mandatory note.
- **Human rejects a Hold:** nothing posts.
- Ledger entries are keyed to the invoice, so the same invoice can never post twice.
- **Order of checks:** the duplicate check (S5) runs before reconciliation (S7). An exact duplicate never touches the ledger.

**Why:** If Held invoices reserved quantity, a junk invoice could block genuine ones, and every reservation would need releasing on reject. The re-check at approval closes the "two Held invoices both approved" gap. The duplicate check and the ledger cover each other's blind spots.

**Trade-off accepted:** Two invoices pending at once can each look fine on their own until a human approves one. The pending-quantity info and the re-check mitigate this.

---

## D-013: Bank-detail check (EC-E)
*Date: 2026-12-22 · Phase 2 · Claude's recommendation (default)*

- The account number and IFSC are extracted from the invoice and compared with the vendor master.
- Comparison: **normalise the format only** (strip spaces and hyphens, uppercase the IFSC), then an **exact** match. Never fuzzy.
- Any difference, even in the IFSC alone → **Hold**, with the next action: "Verify by phone using a known contact from the vendor master, not the contact on this invoice."
- This **overrides an otherwise clean approval.**
- Bank details missing on the invoice → no flag, because payment uses the vendor master.
- Format validation: an IFSC is 4 letters + "0" + 6 alphanumerics; an account number is digits only.
- The UI masks account numbers, showing only the last 4 digits.

**Why:** Fraudulent invoices are built to pass every other check. "The most dangerous invoice is the one that passes every other check." It is a Hold, not a Reject, because vendors legitimately change banks, and the fix belongs in the vendor-master process.

**Trade-off accepted:** An extraction misread of one digit holds a genuine invoice. That is safe under fail-closed, and for text PDFs the ground-check catches it.

---

## D-014: Scanned invoice with no PO number (EC-D)
*Date: 2026-12-22 · Phase 2 · Follows from D-008 (default)*

- **No PO reference on the invoice → always Hold** ("No PO, no pay"). The system never auto-pays against an inferred PO.
- The system still does the legwork. It searches the vendor's open POs and ranks candidates by line matches and amount fit, e.g. "PO-4471: 3 of 3 lines match, amount within 0.5%".
- **The reviewer confirms with one click** (uses D-004). Confirming re-runs reconciliation and the ledger against that PO.
- No candidates → "No matching open PO: route to the buyer."

**Why:** Paying against a PO the vendor never cited would be the system guessing. Suggesting the PO removes most of the manual work while keeping a human on the authorisation.

**Trade-off accepted:** Every no-PO invoice costs one human click, even when the match is obvious. This replaces the earlier default A-11 ("auto-link if exactly one strong candidate").

---

## D-015: Locale: India (INR, GST, GSTIN, IFSC)
*Date: 2026-12-22 · Phase 2 · Follows from Rishi's edge-case design (default)*

- All amounts are in INR. Vendor identity is GSTIN-first.
- Tax is GST: either CGST + SGST (same state) or IGST (inter-state).
- Tax is checked for arithmetic and for a plausible rate.
  - Valid rates live in config. Current slabs since the Sept 2025 GST rationalisation: 0/5/18/40%, plus special rates.
  - Re-verify these against an official source before building the rule.

**Why:** Rishi's edge cases are already in Indian terms (₹, GSTIN, IFSC), and it's realistic test data for an Indian mid-size company.

**Trade-off accepted:** No multi-currency support. A non-INR invoice → Hold.

---

## D-016: Backend: FastAPI (Python)
*Date: 2026-12-22 · Phase 3 · Decided by Rishi*

**Options:** FastAPI vs Next.js API routes.

**Chosen:** FastAPI.

**Why:**
- Python is Rishi's strongest language, and the decision engine is what he'll be questioned on.
- It has the best PDF and string-matching libraries (pdfplumber, rapidfuzz).
- Pydantic models define the data shape *and* serve as Gemini's output schema.
- Every rule gets a pytest test.

**Trade-off accepted:** Two languages (TypeScript for the UI, Python for the engine), plus cross-origin (CORS) setup between them.

---

## D-017: Live updates: SSE backed by the DB
*Date: 2026-12-22 · Phase 3 · Decided by Rishi*

**Options:** SSE vs polling vs WebSockets.

**Chosen:** SSE (server-sent events).

**Why:** The server pushes each stage the moment it finishes, so the run view feels genuinely live. WebSockets would be overkill because nothing flows from browser to server mid-run.

**How it stays robust:** every stage result is written to the DB *before* it is streamed. If the page is refreshed mid-run, the stream replays the stages already done and then continues. Polling remains a fallback if SSE misbehaves on the host.

**Trade-off accepted:** Slightly more moving parts than polling.

---

## D-018: Database: Postgres (hosted)
*Date: 2026-12-22 · Phase 3 · Decided by Rishi*

**Options:** Postgres vs SQLite vs DuckDB.

**Chosen:** Hosted Postgres (Neon free tier).

**Why:**
- Data survives restarts and redeploys, whatever the app host does.
- Row locks stop two simultaneous runs from using the same PO balance (the ledger is money).
- Dashboard filters are plain SQL, and stage outputs can be stored as JSON.
- Original PDFs are stored in the DB as binary (bytea), so there's no separate file-storage service.

Rejected:
- **SQLite:** loses its file on serverless or sleeping hosts.
- **DuckDB:** built for analytics, not many small transactional writes.

**Trade-off accepted:** An external service, reached through one connection string. Cold starts on Neon's free tier are typically sub-second.

---

## D-019: Extraction: Gemini reads every PDF; pdfplumber detects and verifies
*Date: 2026-12-22 · Phase 3 · Decided by Rishi*

**Options**
- **A:** Gemini reads every PDF (text or scan) into a fixed schema; pdfplumber detects scans and grounds the values.
- **B:** Text PDFs send plain text to Gemini; scans send the image. Two reading paths, and table layout gets lost.
- **C:** Text PDFs use pdfplumber + hand-written patterns with no AI; only scans go to Gemini. Breaks with every new vendor layout.

**Chosen:** A.

**How it works:**
- **The schema fixes the output, not the input.** Every field can be null, and the prompt says "if it's not on the invoice, return null; never guess".
- Line items are a list of any length.
- A `document_type` field (invoice / credit note / other) catches non-invoices.
- An `other_notes` field is for display only and never used by the rules.
- Weird invoices therefore pass through safely and land in Hold, saying what's missing.
- **pdfplumber** (no AI, local, free) does two jobs: (1) text vs scan detection; (2) grounding, i.e. checking that each extracted value appears in the text layer.
- **Field confidence** comes from verifiable signals, strongest first: grounding → arithmetic consistency → format validators (GSTIN check digit, IFSC pattern, dates) → the model's self-reported confidence as a tie-breaker.
- Invalid output → retry once → fallback model → Hold "extraction failed".

**Why:** One reading path for every layout, which is what the brief's "different vendors format them differently" needs. The AI may read, but nothing it reads is trusted until code has verified it.

**Trade-off accepted:** Scans can't be grounded against a text layer, so they rely on arithmetic, format and model-confidence checks. That's a named limitation.

---

## D-020: Hosting: Vercel only (two projects) + Neon, all free
*Date: 2026-12-22 · Phase 3 · Decided by Rishi*

**Options:** Vercel + Render + Neon · Vercel only + Neon · Railway/Fly.

**Chosen:** Vercel only. One repo holds two Vercel projects, `frontend/` (Next.js) and `backend/` (FastAPI, which Vercel supports natively), plus Neon Postgres via the Vercel marketplace. Gemini runs on the free tier.

**Why:**
- Free is a hard requirement.
- Render's free tier sleeps after 15 minutes with about a one-minute wake-up, which is bad when a grader clicks the link cold.
- Vercel functions start in seconds, stream by default, and run up to 300 s on Hobby. Our pipeline needs about 10–30 s.

**Constraints we design around:**
- **No background workers.** The pipeline runs *inside* the SSE request. Each stage is saved to the DB as it completes, so reopening the stream resumes from the last completed stage. A run lock prevents double execution.
- **Request bodies are capped at about 4.5 MB.** Uploads are capped at 4 MB with a clear message, and test scans are kept under it.
- **Gemini free-tier quota is not guaranteed.** Mitigations: `GEMINI_FALLBACK_MODEL`, fail-closed to Hold, a quota check before the demo, and a backup demo video.

**Trade-off accepted:** Serverless limits (duration, body size) instead of a long-running server. At real production volume, we'd move the pipeline to a queue + worker. That's a named next step.
