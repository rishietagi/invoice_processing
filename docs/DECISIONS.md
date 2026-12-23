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

---

## D-021: PO ledger is append-only
*Date: 2026-12-22 · Phase 4 · Decided by Rishi*

**Options:** append-only `ledger_entries` vs a `billed_qty` counter on each PO line.

**Chosen:** append-only.
- Each approval adds a row; nothing is updated or deleted.
- Corrections are reversing rows.
- Open amount = ordered − sum of entries.

**Why:** This is how accounting works: you never erase, you post a correction. There's a full history of who drew down what and when, and the balance can always be proven.

**Trade-off accepted:** The open amount is calculated (a view), not stored. That's negligible at this size.

---

## D-022: Extracted data: key columns + full JSON
*Date: 2026-12-22 · Phase 4 · Decided by Rishi*

**Options:** key columns + JSON · fully normalised tables · all JSON.

**Chosen:** key columns + JSON. The fields the rules query (vendor, normalised invoice number, total, dates, PO, bank) are real columns. The full extraction (line items, per-field confidence, grounding results) is JSONB.

**Why:** The duplicate check is a simple indexed query. Line items are only processed in Python, so normalising them adds code without benefit.

**Trade-off accepted:** Data lives in two places on the invoice row.

---

## D-023: System verdict is immutable; final outcome is separate
*Date: 2026-12-22 · Phase 4 · Decided by Rishi*

**Options:** immutable `system_verdict` + separate `final_outcome` vs one overwritten status.

**Chosen:** immutable + separate.

**Why:** The audit trail always shows both, e.g. "System: Hold (bank details changed) → Priya approved: called vendor on the known number." It also lets us measure how often humans overrule the system, which is the basis for tuning the rules.

**Trade-off accepted:** Two status fields to show in the UI.

---

## D-024: SQLAlchemy 2.0
*Date: 2026-12-22 · Phase 4 · Decided by Rishi*

**Options:** SQLAlchemy 2.0 · SQLModel · raw SQL.

**Chosen:** SQLAlchemy 2.0 with psycopg 3. Tables are created by `create_all` plus a seed script.

**Why:** It's the industry standard and easy to defend, with typed models and solid support for JSONB and row locks (`FOR UPDATE`).

**Trade-off accepted:** More verbose than SQLModel. No Alembic migrations, a named limitation for a 7-day build.

---

## D-025: Data defaults
*Date: 2026-12-22 · Phase 4 · Claude's recommendations, accepted by Rishi*

- **Money** is `NUMERIC(14,2)`, never float, because float can't represent ₹0.10 exactly.
- **Run IDs** are displayed as RUN-0001.
- **Reviewers** type their name; there's no login (a named limitation).
- **DB backstop:** a partial unique index on `(vendor_id, invoice_number_norm) WHERE is_approved`. Even buggy code can't approve the same invoice twice.
- **Row locks** (`SELECT … FOR UPDATE`) on PO lines when posting to the ledger, so concurrent runs can't both use the same balance.
- **Neon pooled connection string,** because serverless functions open many short-lived connections.
- **Added during the build (2026-12-22):** two small database triggers make D-021 and D-023 guarantees, not just conventions:
  - `ledger_entries` refuses UPDATE and DELETE (append-only).
  - `runs.system_verdict` can't change once set.

  Verified, along with the ledger uniqueness rule, in a rolled-back test transaction.

---

## D-026: Skeleton deploy moved from Day 2 to Phase 8
*Date: 2026-12-22 · Day 2 · Decided by Rishi*

**Options:**
- Deploy a skeleton on Day 2 to surface hosting surprises early (Claude's original plan).
- Deploy once, in Phase 8.

**Chosen:** deploy in Phase 8.

**Why:** Focus the early days on the working pipeline.

**Trade-off accepted:** Vercel-specific surprises surface later, with less time to react:
- Python function packaging
- SSE behaviour through Vercel's proxy
- the 4.5 MB body limit
- Neon connections from serverless

Mitigation: keep the code Vercel-friendly from the start (`app` entrypoint, no local file writes, env-based config), and leave a full buffer day before the video.

---

## D-027: Gemini models: `gemini-3.5-flash-lite` primary, `gemini-3.1-flash-lite` fallback
*Date: 2026-12-22 · Day 2 · Decided by Rishi, on evidence from the smoke test*

**Evidence:** one real text PDF → JSON schema, on Rishi's free-tier key.

| Model | Result |
|---|---|
| 3.8-flash | 503 "high demand" |
| 3.6-flash | correct in 80 s, then errored |
| 3.7-flash | hung > 200 s |
| **3.5-flash-lite** | correct in 8 s / 2.6 s |
| **3.1-flash-lite** | correct in 3.8 s |

**Why:** Pick by evidence (availability, speed, accuracy on our own invoices), not by the model's name. The fallback is from a different generation, so it's less likely to be overloaded at the same moment.

**Trade-off accepted:** Lite models may be weaker on scans. **Re-test on the scanned EC-D invoice.** If accuracy suffers, promote a larger Flash model to primary and keep a lite model as the fallback.

**Consequences for the build (Phase 5):**
- An explicit per-call timeout.
- Our own retry policy (primary once → fallback once → Hold), because the SDK's internal retries can silently exceed Vercel's 300 s.
- Amounts extracted as strings → `Decimal`.

---

## D-028: Concurrent duplicate submission (race condition) is a test, not a headline edge case
*Date: 2026-12-22 · Day 2 · Claude's recommendation, accepted by Rishi ("use your recommendation")*

**Options:**
- A 5th live edge case.
- A live sub-variant of EC-A.
- **An automated concurrency test + an interview talking point.**

**Chosen:** an automated test + talking point. The test fires two runs of the same invoice at the same moment and asserts exactly one ends up Approved; the DB backstop (D-025) blocks the other, which fails closed to Hold.

**Why:** The scenario is realistic: a vendor emails both AP and the buyer, and both forward the invoice. But it's poor as a live demo: simultaneous uploads are flaky live, the protection is invisible to a buyer, and it would exceed the brief's 2–4 edge cases.

**Trade-off accepted:** Not visible in the demo video. It's covered in the interview instead (INTERVIEW_PREP Phase 4, Q2).

---

## D-029: Rules are Python functions; thresholds live in `policy.toml`
*Date: 2026-12-22 · Phase 5 · Decided by Rishi*

**Options**
- **A:** Python functions + thresholds in one config file.
- **B:** Rules as data (YAML/JSON) read by a generic engine.
- **C:** Rules stored in the DB and editable in the UI.

**Chosen:** A.
- Each rule is a small function returning *rule code, outcome, message, evidence*, with its own test.
- The thresholds (2%, ₹500, 10%, 30 days, scan detection, description-match score, valid GST rates, AI timeouts) live in `backend/app/policy.toml`.
- The policy is validated at startup by Pydantic, so a typo stops the app instead of silently loosening a control.

**Why:** "Thresholds are policy, so finance owns them in config. Rule logic is a control, so it's code, reviewed and tested." That's the separation an auditor wants. B would mean building a mini rules language, which is over-engineering for a week. C risks breaking a control from a screen; it's named as a next step.

**Trade-off accepted:** Changing a rule's *logic* needs a developer.

---

## D-030: Rule refinements made while building S3–S8 (step 5.2)
*Date: 2026-12-22 · Phase 5 · Claude's choices, flagged to Rishi for confirmation (default until he objects)*

1. **Tolerance base = invoiced quantity at the PO price, not the full PO line value.**
   - Limit = min(2% × invoiced qty × PO rate, ₹500).
   - Why: for a partial invoice against a big PO line, 2% of the *whole* line would be too generous. The tolerance should scale with what's being billed now.
   - The happy path is unaffected: 50 × ₹120 = ₹6,000 → limit ₹120.
2. **A GST total that isn't printed is accepted only if it's provably derived.**
   - Gemini returned a "GST total" of ₹10,738.80 that the invoice never prints. It computed it despite being told not to, and grounding caught it on the first real invoice.
   - Rule: such a value passes only if it equals the sum of CGST/SGST/IGST lines that are themselves verified in the text. It's labelled "derived, not printed" in the trail. Otherwise → EXT-UNGROUNDED (Hold).
   - The prompt is also tightened (tax_total = null if not printed).
   - Interview story: *the verification layer caught the AI computing a value on day one.*
3. **VEN-NO-GSTIN → Hold.** A vendor matched by name alone, with no supplier GSTIN printed, can't be approved. A GST tax invoice must show it for input tax credit.
4. **New rules beyond the draft catalogue**, all Hold:
   - **EXT-BILL-TO:** the invoice is billed to another entity's GSTIN.
   - **TAX-TYPE:** IGST charged on an intra-state supply, or CGST+SGST on an inter-state one (the vendor's GSTIN state vs ours).
   - **VEN-GSTIN-NOT-ON-FILE:** the vendor name matches but the GSTIN isn't theirs (possible impostor).
   - **EXT-DATE-RANGE:** the invoice is future-dated or over a year old.
5. **The approval guard (DEC-INCOMPLETE).** Approve needs every stage S3–S7 to have *run* and produced at least one **pass**. "No problems found" isn't enough. This is fail-closed in code.
6. **Company identity in `policy.toml`** (`[company]`: name + GSTIN), used by EXT-BILL-TO and TAX-TYPE.

---

## D-031: Pipeline mechanics decided while building 5.3
*Date: 2026-12-22 · Phase 5 · Claude's choices, flagged to Rishi*

1. **S8 commits the verdict and the ledger posting in ONE database transaction.** The process map originally had S10 post the ledger.
   - Why: the system verdict is immutable once written (D-023). If the ledger posting failed *after* an "approve" was written, we'd have an approval with no draw-down, or a verdict we're not allowed to correct.
   - Now S8 does all of this atomically: lock the PO lines (`FOR UPDATE`), re-check the open balance under the lock, post the entries, mark the invoice approved (the unique-index backstop fires here), and write the verdict.
   - If the balance changed concurrently → **LEDGER-CHANGED** (Hold). If a twin was approved concurrently → **DUP-RACE** (Hold).
   - S10 just records completion and reports what was posted.
2. **The explanation is grounded too.**
   - Every number in the AI's explanation must appear in the facts it was given; otherwise the draft is discarded and the template is used.
   - When nothing was extracted (e.g. stopped at intake), the AI is **not called at all**.
   - Lesson from the live test: the AI called fields "missing" that were only *skipped*. The number check can't catch semantic drift, so we constrain the inputs: "not checked" is spelled out, and "the only problems are the listed rules" is in the prompt.
3. **"Sticky" model.** S9 tries first whichever model just succeeded in S2. The primary has been returning 503s, and this avoids paying a timeout twice.
4. **"Running" status is streamed but not committed separately.** It's saved together with the stage result, which halves the DB round trips. Results are still persisted before they're streamed (D-017).
5. **The concurrency test (D-028) passes on real Postgres.** Two simultaneous copies → one Approve, one Hold (LEDGER-CHANGED). It runs in a throwaway schema and is opt-in (`RUN_DB_TESTS=1`).

**Known limitation:** from India, each DB round trip to Neon (US-East) is about 250 ms, so a full run takes ~45–60 s locally. Deployed on Vercel next to Neon, this should drop to a few seconds plus the AI calls. Verify in Phase 8.

---

---

## D-032: EC-A and EC-C built (Phase 6, part 1)
*Date: 2026-12-22 · Phase 6 · Rishi asked for both edge cases together; details are Claude's, flagged*

1. **PO-4471 quantities raised to 500 reams / 100 boxes / 40 staplers** (from 200 / 50 / 20).
   - Why: the happy path used 100% of the PO, so any repeat invoice would *also* be stopped by the ledger.
   - Now the happy path is a partial draw-down, and each duplicate case is stopped by the duplicate rule *alone*. The demo proves each control on its own merit.
2. **Disguised-duplicate rules added (D-009 completed):**
   - **DUP-SUSPECT:** different number, same vendor + total (±₹1) + PO, within 30 days, non-recurring POs → Hold, with both invoices side by side.
   - **DUP-PERIOD:** recurring PO, same service period already billed → Hold.
   - **DUP-PERIOD-MISSING:** recurring PO with no service period printed → Hold ("can't tell which month is billed").
   - Service periods are normalised ("December 2026" = "Dec-2026" = "12/2026"). Monthly invoices for different months are *not* flagged, so there's no alert fatigue.
3. **S5 looks up the PO by reference** (a shared pure function, `lookup_po`), because duplicate checks need "same PO" but S5 runs before S6.
4. **The LEDGER-OVERRUN message now states the open amount** ("60 already billed (40 still open)"). Found live: the AI explanation used "40" (it computed 100 − 60), the number guard rejected it because it wasn't in the facts, and the template was used. The fix is to give the human, and the AI, the number explicitly.
5. **Notable observations (e.g. a near-miss within tolerance) are passed to the explanation only for approvals.** On a rejected duplicate they were irrelevant noise.

**Demo samples (run in order on a freshly reset DB):**

| Sample | Expected | Live result |
|---|---|---|
| 01 happy | APPROVE | ✅ RUN-0001 |
| 02 "INV42" | REJECT, DUP-EXACT only | ✅ RUN-0002 |
| 03 "AOS/2026/118" | HOLD, DUP-SUSPECT only | ✅ RUN-0003 |
| 04 split 1 (60 + 60) | APPROVE, IGST | ✅ RUN-0004 |
| 05 split 2 (60 + 40) | HOLD, LEDGER-OVERRUN only (laptops 20 over; bags 40 of 40 OK) | ✅ RUN-0005 |

---

## D-033: EC-D and EC-E built (Phase 6, part 2)
*Date: 2026-12-22 · Phase 6 · Claude's implementation details, flagged*

1. **PO suggestions for invoices without a PO (EC-D, completes D-014).**
   - Only the vendor's **open** POs are ranked. Closed ones are listed as excluded.
   - Score out of 100:
     - 60 × share of invoice lines matched (same deterministic cascade as S7)
     - 25 × share of rates within tolerance
     - 15 × share of quantities within the open balance
   - "Strong match" = all three at 100%. The top 3 are shown with their evidence.
   - The verdict is always **Hold**. The system never pays against a PO the vendor didn't cite. S7 is skipped until a reviewer confirms the PO; the confirm-and-recheck action comes with the D-004 review UI.
2. **The bank-detail rule (EC-E, D-013) lives in S4.**
   - Exact match after format normalisation. Account *or* IFSC different → **Hold**.
   - Numbers are masked (••••4821).
   - The next action names the **phone number on file**, never the one on the invoice.
   - No bank details printed → info. Invoice has bank details but none are on file → Hold.
3. **Scanned test data is genuinely a scan.** The rendered invoice is rasterised (150 dpi greyscale), rotated ~0.7°, with noise, blur and JPEG compression, saved as an image-only PDF with 0 characters of text layer. Pillow comes via pdfplumber, so no new dependency.
4. **Model re-test on a scan (the D-027 caveat) PASSED.** `gemini-3.5-flash-lite` read the scanned invoice 100% correctly: GSTIN, number, date, both lines, all amounts, bank details, and no PO. The model choice stands.
5. **GST half-rate fix (found live).**
   - On the Orbit invoice, the fallback model copied "CGST @ 9%" into the line's GST rate, and TAX-RATE wrongly held "9% vs PO 18%".
   - Fixes:
     - the rule now accepts half the PO rate on CGST + SGST invoices (9% + 9% = 18% is how intra-state GST is printed)
     - the prompt now says a line's GST rate is only what's printed on that line
   - A genuinely wrong rate (e.g. 12%) still holds.

---

## D-034: UI direction "Stamp & ledger", plus human review in scope (Phase 7)
*Date: 2026-12-22 · Phase 7 · Direction chosen by Rishi; details by Claude*

**Options:** Stamp & ledger · Bank statement · Operations console.

**Chosen:** Stamp & ledger.

**The design system:**
- **Colours:**
  - paper `#F3F6F2` (cool, faintly green ledger paper, deliberately not warm cream), sheet `#FBFCFA`
  - ink-navy `#1C2541`, secondary `#4A5468`, rules `#D6DED5`
  - approve `#2F6B4F`, hold `#94590A` (text) / `#A86A12` (stamp ink), reject `#B3261E`
- **Type:** IBM Plex Sans, with tabular figures for all money. Plex Sans Condensed Bold only for the stamp, the only place capitals appear.
- **Layout:** the real invoice (rendered to an image by `GET /runs/{id}/preview.png`, so there's no browser PDF chrome) on the left. The 11 checks are ruled ledger rows (numbered, because they're a real sequence) on the right.
- **The one bold element:** the verdict stamp, pressed onto the blank lower half of the invoice with an uneven-ink mask. It animates once, only when the verdict arrives live, and respects reduced motion. A reviewer's decision adds a second, smaller stamp ("APPROVED by Priya").
- **Plain language:** rule codes are translated for people (BANK-MISMATCH → "bank details changed"), and RUN numbers in messages are links (so "compare with RUN-0001" is one click). Passed checks are quiet ticks; only problems get filled markers.

**Scope pulled forward (we're ahead of plan):** human review (D-004) and confirm-PO-and-re-check (D-014).
- `POST /runs/{id}/review` takes approve / reject / confirm_po. Reviewer name and note are mandatory.
- Approve goes through the same locked ledger re-check (a person can't approve past the PO balance). Confirm PO re-runs every check against that PO.
- The system verdict is never changed; the review sets the final outcome.
- Also added: `GET /samples` + `POST /samples/{file}/runs` (the sample picker, A-05), `GET /stats` (dashboard), and a shared `app/ledger.py`.

**Live-tested review flows:**
- no note → refused
- approve without a PO → refused
- confirm PO-4474 on the scan → re-checked and approved
- approve the overrun → refused ("only 40 open")
- approve the bank change after a call-back → approved
- review an approved run → refused

**History page (Rishi asked for a list where a person can see everything approved, rejected and on hold, and act on it):**
- `/history` opens on a **review queue**: "Waiting for review" first, then Approved, Rejected and All, with search by vendor, invoice number or RUN id.
- Each row opens the invoice with the review panel. **Approve/reject is deliberately NOT a one-click button in the list**: approving needs a name, a note and the evidence on screen, so list-level approval would bypass the control.
- Above the list:
  - totals by outcome as **stat tiles** (count + compact ₹ in lakh/crore, icon + word), not a chart
  - **"Why invoices stopped"** as a single-series horizontal bar list (one hue, values labelled next to the bars, a tooltip per bar)
  - a line noting how many holds reviewers released (the D-023 measure)

**Colours validated with the dataviz checker** (`validate_palette.js`), which failed the first draft:
- The approve green and the bar blue read as grey.
- Hold vs reject was too close (ΔE 13.8 < 15).

Revised, now passing every check:
- approve `#2B7A4E`
- hold marks/stamp `#B98012`, with a separate darker hold **text** colour `#8A5A06` (5.4:1)
- reject `#A51D3A`
- bar `#2F64A8`

All text versions are ≥ 4.8:1 on paper.

**Redesign pass (Rishi: "pretty basic, make it look nice, change the font, remove Meridian Retail"; creative decisions delegated):**
- **Name:** first "Countersign", then renamed by Rishi on 23 Dec to plain **Invoice Processor**. (The original draft had a stamp-and-tick logomark. "Meridian Retail" is removed from the UI; it remains only as the Bill-To company inside the test invoices.
- **Fonts:**
  - **Newsreader** (serif, optical sizing) for headlines, verdicts and big amounts
  - **Manrope** (sans, tabular figures) for the UI
  - **Barlow Condensed Bold** for the stamp
- **The checks are now an audit trail:**
  - three phases (Reading the invoice / Checking it / Deciding)
  - a rail that fills as checks settle, with an icon per check
  - **"AI" tags on the only two AI steps** and a **time on every step**
  - a live progress bar while running
  - the money check (S7) and any problems open automatically when the run finishes
- **Visual evidence, drawn from each rule's recorded evidence:**
  - tolerance meter ("₹60 of ₹120 allowed")
  - PO balance bar (billed before / this invoice / left, or the overrun in red)
  - side-by-side comparisons for bank changes and duplicates
  - PO-suggestion fit meter
- **Verdict:** a large serif verdict plus a facts strip of PO, checks passed, **rules took X ms** and **AI reading took Y s**. That's the core principle, measured on screen.
- **Home:**
  - a serif headline and four "what gets checked" ticks
  - an upload tray
  - an illustration of three stamped sheets (static; the live stamp stays the one animation)
  - prepared invoices as perforated paper slips, each with its expected verdict as a mini stamp
- **The review re-check** (after confirm-PO) is now shown in "Ledger and reviews".

**Follow-up (23 Dec, Rishi):** all stamp visuals were removed: the sample-slip mini stamps (now plain tinted tags), the header logomark, the hero illustration, and the verdict stamp on the invoice preview. The UI keeps the ledger palette, the serif/sans typography, the audit trail and the evidence visuals. The verdict is shown in the verdict block only. (The direction's name "Stamp & ledger" is now historical.)

**Follow-up (23 Dec, Rishi), home page:** no sample is shown twice. The edge-case section keeps its 4 cases (samples 02, 03, 05, 06, 07). The slips section is now "Prepared invoices" ("other situations it handles") and shows only the other 5 (01, 04, 08, 09, 10), numbered 1–5. Edge cases point to "prepared invoice 1/2" as their prerequisites.

**Follow-up (23 Dec, Rishi), hero and future scope:**
- The hero copy was rewritten in plainer words.
- A one-line "Future scope" (email intake, three-way match) was added under the checks.
- A small "Read from email inbox · Future scope" button beside "Choose a file" opens a list of the planned next steps. It is clearly labelled as not built.
- Phone fixes: run-page tabs and the header are tighter below `sm`, so 360 px screens don't scroll sideways.

**Next.js 16 note:** with `cacheComponents` on, components that read the URL (`usePathname`, `useParams`) must sit inside `<Suspense>`. The header and run view are wrapped accordingly.

**Design self-critique fixes (from screenshots via headless Edge + Playwright, dev-only):**
- stamps moved off the figures
- rule codes humanised
- the post-review verdict leads with the reviewer's note
- the Decide row shows the verdict colour
- phone layout stacks the summaries

---

**Deferred to Phase 6** (edge-case depth):
- DUP-SUSPECT / DUP-PERIOD (EC-A)
- BANK-MISMATCH (EC-E)
- PO suggestions for PO-MISSING (EC-D)
- Bundled-invoice total matching (D-011), parked unless time allows

---

## D-035: Deploy setup for Vercel (Phase 8)
*Date: 2026-12-23 · Phase 8 · Decided by Rishi (sample location); the rest follows the Vercel docs*

**Options for the demo PDFs** (only `backend/` is deployed, but they lived in the repo-root `samples/`):
- move them into `backend/samples/`
- keep a copy in both places
- leave them at the root and hope Vercel bundles files from outside the root folder

**Chosen:** move them into `backend/samples/`. There's one copy, defined once as `SAMPLES_DIR` in `app/config.py` and used by the API, `make_samples` and `run_samples`. The tests don't depend on it; they render the same specs in memory.

**Other deploy settings (checked against the Vercel docs, 23 Dec):**
- **Entrypoint:** auto-detected at `app/main.py` (exports `app`). No `vercel.json` is needed.
- **Python:** 3.14, read from `backend/.python-version`. Without it, Vercel would default to 3.12.
- **Timeout:** 300 s, which is both the default and the maximum on Hobby with Fluid compute. Our runs take 10–30 s.
- **Streaming:** Vercel's Python runtime supports streamed responses, so SSE works.
- **Request bodies:** capped at 4.5 MB; our 4 MB upload cap stays under it.
- **Dependencies:** split in two.
  - `requirements.txt` holds only what the app needs at runtime, pinned to the tested versions. That's about 150 MB installed, against a 500 MB limit.
  - `requirements-dev.txt` adds uvicorn, reportlab, pytest and playwright. Vercel runs the app without uvicorn.
- **Secrets:** env vars in the Vercel dashboard. Locally, `app/config.py` still reads the repo-root `.env`; on Vercel that file doesn't exist and is ignored.
- **Database:** stays on the Neon **pooled** URL. Prepared statements are already off for PgBouncer transaction mode.

**After the live test (23 Dec):** the raw AI extraction in stage S2's output is masked before it leaves the server (`stage_dict` → `mask_account`). The database keeps the real number because review re-checks need it.

**Trade-off accepted:** CORS allows one origin (`FRONTEND_ORIGIN`, the production frontend URL), so Vercel preview deployments of the frontend can't call the backend. That's fine for a single demo link.
