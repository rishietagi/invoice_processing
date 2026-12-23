# Architecture and tech stack

**Invoice Processor** takes a supplier invoice PDF and decides whether it can be paid: **Approve**, **Hold** (a person must look) or **Reject**. Every decision comes with the evidence behind it.

- Live app: https://invoice-processingfrontend.vercel.app
- API: https://invoice-processingbackend.vercel.app

The case study brief is PS-1, "invoice PDF to PO decision". The reasoning behind each choice is in `DECISIONS.md`; IDs like D-020 below point there.

---

## 1. The one idea the design is built on

> **The AI reads and explains. The rules decide. When in doubt, fail closed to Hold.**

- The LLM (Gemini) is used in exactly two places:
  - turning the PDF into structured fields (stage S2)
  - writing a plain-English explanation of a decision that has already been made (stage S9)
- Everything in between is deterministic Python: about 40 rule codes over six stages, with thresholds in a config file that Finance owns.
- On the live site the rules take **0–5 ms** per invoice. The AI reading takes 4–12 s.
- The decision is the same every time for the same inputs, it can be explained, and it can be tested.

Why this split: an LLM is very good at reading messy documents and very bad at being accountable. Payment approval has to be repeatable and auditable, so the AI never gets a vote. If it fails, misreads or isn't sure, the invoice is held rather than guessed at (D-005, D-019).

---

## 2. Diagrams

| Workflow and every check | Architecture |
|---|---|
| ![Workflow](diagrams/workflow.png) | ![Architecture](diagrams/architecture.png) |

The sources are plain HTML in `docs/diagrams/`. To re-render them, run headless Edge via Playwright and screenshot `#diagram` at 2× scale.

---

## 3. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | **Next.js 16** (App Router), React 19, TypeScript | A typed UI, and Vercel deploys it with no configuration (D-006) |
| UI | **Tailwind CSS 4**, shadcn/ui on Radix | Accessible primitives (tabs, tooltips) without a heavy component library |
| Backend | **FastAPI** (Python 3.14) + Pydantic | Python has the PDF and AI tooling. Pydantic validates the AI's JSON against a schema (D-016) |
| PDF | **pdfplumber** (pypdfium2) | Reads the text layer to detect scans and to ground the AI's reading in the real text. Also renders the preview image |
| AI | **Google Gemini**: `gemini-3.5-flash-lite`, falling back to `gemini-3.1-flash-lite` | Reads text PDFs and scans natively and returns structured JSON. The free tier covers the case study (D-007, D-027) |
| Database | **Neon Postgres** via SQLAlchemy 2 + psycopg 3 | A real relational database for money, constraints and triggers. Free, serverless, pooled connections (D-018, D-024) |
| Hosting | **Vercel**: two projects from one repo (`frontend/`, `backend/`) | Free, no server to keep awake, streaming supported, 300 s function limit (D-020, D-035) |
| Matching | **RapidFuzz** | Fuzzy description matching when a line has no item code (D-011) |
| Tests | **pytest** (101 tests), **Playwright** (end-to-end on the live site) | Rules are unit-tested on the same invoices the demo uses |
| Test data | **reportlab** | Generates the 10 demo invoices in two layouts, including scanned images |

---

## 4. How one invoice flows through the system

1. **Upload:** `POST /runs` with the PDF (4 MB cap). The PDF is stored in Postgres and a run is created as `pending`.
2. **Watch:** the run page opens `GET /runs/{id}/events`, a Server-Sent Events stream. **The pipeline runs inside this request**: there's no background worker, which suits serverless hosting (D-017, D-020).
3. **Each stage is saved to the database first, then streamed** to the screen. That gives three properties:
   - **Reconnect:** if the connection drops, reopening the page replays what's done and continues from there.
   - **No double execution:** a **run lock** (a `locked_until` lease with a heartbeat) means a second tab *tails* the run instead of running it again.
   - **No second AI bill:** a restarted run reuses the saved AI extraction instead of paying for a second call.
4. **S8 Decide** writes the verdict and the PO ledger draw-down **in one transaction**, so an approval and its effect on the PO balance can't get separated.
5. **S9 Explain** writes the explanation from the rule results only. If the AI is down, a template writes it.
6. **Review:** a held invoice is resolved with `POST /runs/{id}/review` (approve / reject / confirm PO). Confirming a PO re-runs every rule against that PO before deciding.

### The 11 stages

| # | Stage | Kind | Question it answers |
|---|---|---|---|
| S0 | Intake | rules | Is this a usable PDF? Have we already approved this exact file? |
| S1 | Read document | pdfplumber | Text PDF or scan? Readable? |
| S2 | Extract | **AI** | What does the invoice say? (fixed JSON schema) |
| S3 | Validate extraction | rules | Can we trust what was read? |
| S4 | Vendor check | rules | Who is asking to be paid, and to which account? |
| S5 | Duplicate check | rules | Have we seen this invoice before, in any disguise? |
| S6 | PO match | rules | Was this ordered? |
| S7 | Reconcile vs PO | rules | Line by line, and against what's already billed |
| S8 | Decide | rules | Reject > Hold > Approve |
| S9 | Explain | **AI** | Why, in plain English, and what to do next |
| S10 | Record | | Run saved with every rule and its evidence |

---

## 5. Catalogue of checks

Every check runs, and every problem is collected (D-003), so a reviewer sees all the issues at once, not just the first.

**Outcomes:**
- **Reject** is used for only four checks, where paying is clearly wrong: `DUP-FILE`, `DUP-EXACT`, `DUP-PREVIOUSLY-REJECTED`, `VEN-BLOCKED`.
- **Hold** covers every other problem, so a person decides.

| Stage | Check | Code | Outcome |
|---|---|---|---|
| S0 | Real PDF, not empty, ≤ 4 MB | `FILE-INVALID` | Hold |
| S0 | Exact same file (SHA-256) already approved | `DUP-FILE` | **Reject** |
| S1 | Opens and has pages | `DOC-UNREADABLE` | Hold |
| S2 | Both AI models failed or timed out | `EXT-FAILED` | Hold |
| S3 | Document is a tax invoice | `EXT-NOT-INVOICE` | Hold |
| S3 | Mandatory fields present | `EXT-MISSING-FIELD` | Hold |
| S3 | GSTIN check digit valid, dates and amounts parse | `EXT-FORMAT` | Hold |
| S3 | Date not in the future, not over a year old | `EXT-DATE-RANGE` | Hold |
| S3 | Line maths, subtotal + GST = total (±₹1) | `EXT-MATH` | Hold |
| S3 | Billed to our company's GSTIN | `EXT-BILL-TO` | Hold |
| S3 | Key values actually appear in the PDF text (text PDFs) | `EXT-UNGROUNDED` | Hold |
| S3 | AI reported fields it couldn't read clearly | `EXT-LOW-CONFIDENCE` | Hold |
| S4 | Vendor identified by GSTIN | `VEN-UNKNOWN`, `VEN-NO-GSTIN`, `VEN-GSTIN-NOT-ON-FILE` | Hold |
| S4 | Vendor blocked | `VEN-BLOCKED` | **Reject** |
| S4 | Vendor inactive | `VEN-INACTIVE` | Hold |
| S4 | Bank account + IFSC match the vendor master | `BANK-MISMATCH` | Hold |
| S4 | No bank details on file to compare | `BANK-NO-MASTER` | Hold |
| S5 | Same vendor + normalised number (INV-0042 = INV42) already approved | `DUP-EXACT` | **Reject** |
| S5 | Same number was rejected before | `DUP-PREVIOUSLY-REJECTED` | **Reject** |
| S5 | Same total + PO within 30 days under a new number | `DUP-SUSPECT` | Hold |
| S5 | Recurring PO: same service month billed twice | `DUP-PERIOD` | Hold |
| S5 | Number already used with a different total | `DUP-NUMBER-CONFLICT` | Hold |
| S5 | A copy is already waiting for review | `DUP-IN-QUEUE` | Hold |
| S6 | PO quoted ("no PO, no pay"); if not, the likely PO is suggested | `PO-MISSING` | Hold |
| S6 | PO exists, is open, belongs to this vendor | `PO-NOT-FOUND`, `PO-CLOSED`, `PO-VENDOR-MISMATCH` | Hold |
| S6 | Currency is INR | `CUR-MISMATCH` | Hold |
| S7 | Each line matched (item code, else description ≥ 80%) | `LINE-UNMATCHED` | Hold |
| S7 | Price over the PO by more than min(2%, ₹500) | `TOL-PRICE` | Hold |
| S7 | Price more than 10% under the PO | `TOL-UNDER` | Hold |
| S7 | GST rate and type (CGST+SGST same state, IGST other state) | `TAX-RATE`, `TAX-TYPE` | Hold |
| S7 | This bill + earlier approved bills ≤ PO quantity | `LEDGER-OVERRUN` | Hold |
| S8 | Another invoice drew down the same PO meanwhile | `LEDGER-CHANGED`, `DUP-RACE` | Hold |

The thresholds (tolerance, duplicate window, GST rates, upload size, AI timeouts) are in `backend/app/policy.toml`. They're validated at startup, so a typo stops the app instead of quietly loosening a control (D-029).

### The four edge cases the build is designed around (D-008)

| Edge case | Why it matters | Caught by |
|---|---|---|
| Disguised duplicate (INV42 vs INV-0042; or the same amount under a new number) | Paying twice is the most common way AP loses money | `DUP-EXACT` (reject), `DUP-SUSPECT` (hold) |
| Split invoices that together overrun the PO | Each invoice looks fine on its own | `LEDGER-OVERRUN`, using the append-only ledger |
| Scanned invoice with no PO number | Messy input plus an unauthorised spend | AI reads the scan; `PO-MISSING` + a suggested PO with evidence |
| Bank details changed | Invoice fraud: a real invoice with the account swapped | `BANK-MISMATCH`; the next step is to call the number already on file |

---

## 6. Data model (summary; full version in `DATA_MODEL.md`)

| Group | Tables |
|---|---|
| Master data | `vendors`, `vendor_gstins`, `purchase_orders`, `po_lines` |
| Run records | `runs`, `invoices` (key columns + the full AI JSON + the original PDF), `stage_results`, `rule_results`, `review_actions` |
| Ledger | `ledger_entries` |

**Master data** is what the company knows before any invoice arrives; it stands in for the brief's spreadsheet. **Run records** are one set per invoice processed. **The ledger** is append-only: each approved invoice adds rows, and nothing is updated or deleted. Corrections would be reversing rows (D-021).

Guarantees enforced by the **database**, not just the code:
- Money is `NUMERIC(14,2)`, never float. Amounts reach the browser as exact decimal strings.
- `ledger_entries` can't be updated or deleted (trigger).
- A run's system verdict is written once and can never change (trigger, D-023). A reviewer's decision is stored next to it, not over it.
- A partial unique index means two **approved** invoices with the same vendor and normalised number can't both exist. Even buggy code can't pay twice (D-025).
- The opt-in concurrency test fires two copies at once on real Postgres: exactly one is approved, the other is held (D-028).

---

## 7. Reliability, safety and security

**AI guardrails:**
- Fixed JSON schema (Pydantic). Invalid output counts as a failed attempt.
- On text PDFs, extracted values are checked against the PDF's own text (`EXT-UNGROUNDED`).
- The model reports fields it found unclear, and those cause a Hold.
- Explicit timeouts; primary → fallback → **Hold**; no hidden SDK retries. Every attempt is recorded in the audit trail.
- The explanation is generated from rule results only and can't change the verdict. There's a template fallback.

**Security:**
- Secrets (Gemini key, database URL) exist only as backend environment variables; the browser only knows the API URL.
- CORS allows only the frontend's origin.
- Bank accounts are shown masked (last 4 digits) everywhere they leave the server, including the raw AI output.
- Sample file names are checked, so path traversal is refused.

**Limits:** 4 MB uploads (Vercel's request cap is 4.5 MB), 300 s per function.

**Verified live (23 Dec):** a 208-check Playwright run against the deployed site.
- All 10 demo invoices gave their intended verdict, each for exactly the intended rule.
- Every review flow, History, the PO view, downloads, a corrupt file, duplicate re-uploads and API edge cases all passed.
- **4.7–12.5 s per invoice**, against ~40 s from India before deployment, because Vercel's `iad1` region sits next to Neon's US-East database.

---

## 8. API

| Method | Path | Purpose |
|---|---|---|
| POST | `/runs` | Upload a PDF, create a run |
| GET | `/runs/{id}/events` | SSE: runs the pipeline (or replays/tails it) and streams each stage |
| GET | `/runs`, `/runs/{id}` | History list (search) and full run detail |
| GET | `/runs/{id}/file`, `/runs/{id}/preview.png` | Original PDF and first-page preview |
| POST | `/runs/{id}/review` | Approve / reject / confirm PO (with name + note) |
| GET | `/samples`, `/samples/{file}`; POST `/samples/{file}/runs` | Demo invoices |
| GET | `/stats`, `/pos` | History tiles, reasons, PO balances |
| GET | `/health`, `/health/db` | Liveness and database check (no connection details exposed) |

---

## 9. Deployment

- **Two Vercel projects from one GitHub repo:**
  - `backend/`: FastAPI is auto-detected at `app/main.py`; Python 3.14 is set in `.python-version`.
  - `frontend/`: Next.js.
- **Backend env vars:** `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL`, `DATABASE_URL` (Neon pooled), `FRONTEND_ORIGIN`.
- **Frontend env var:** `NEXT_PUBLIC_API_URL`.
- **Dependencies:** runtime-only in `requirements.txt` (about 150 MB installed, against a 500 MB limit); local tools in `requirements-dev.txt` (D-035).
- **Resetting the demo database:** `python -m scripts.setup_db --reset` keeps the vendors and POs and wipes the runs.

---

## 10. Known limitations (honest list)

- **Two-way match only** (invoice vs PO). There's no goods-receipt data, so "billed but never delivered" can't be caught yet.
- **The AI is a dependency.** Under Google-side load both models can fail; the invoice is then held (`EXT-FAILED`), not guessed at. This was seen once during testing and cleared within a minute.
- **The pipeline runs inside a web request.** Fine for a demo and modest volume; high volume needs a queue (below).
- **No login or roles.** The reviewer types their name. A real deployment needs authentication and an approval matrix.
- **Indian GST only, INR only.** The GST rate list is illustrative (A-19).
- **Master data is seeded from CSV.** There's no vendor-master UI or ERP sync.

---

## 11. Future scope

| Idea | What it adds | How it would fit |
|---|---|---|
| **Read invoices from email** | No uploads: the AP inbox is watched, and each PDF attachment becomes a run | A mailbox listener (Gmail / Microsoft Graph webhook) calls the same `POST /runs`; the sender address becomes extra evidence for the vendor check |
| **Three-way match** | Catches billing for goods that never arrived | A `goods_receipts` table; S7 compares invoice qty ≤ received qty ≤ ordered qty |
| **Approval limits** | Above ₹X, a manager must also sign off (A-16) | A new rule in S8 + a second review step |
| **Reviewer corrects a misread field** | Fixes AI misreads without re-uploading | Edit a field with a note; every rule re-runs; the original reading is kept |
| **Second AI read on scans** | Two independent reads must agree | Run S2 twice (or with two models) and hold on disagreement |
| **Queue + worker** | Production volume | Move the pipeline off the request; the SSE stream just tails the DB, which it already supports |
| **Thresholds editable in a UI** | Finance tunes policy without a deploy | A versioned policy table instead of `policy.toml` |

---

## 12. Alternatives considered (and why not)

| Considered | Chosen instead | Reason |
|---|---|---|
| Let the LLM decide approve/hold/reject | Deterministic rules | Payment decisions must be repeatable, explainable and testable (D-019) |
| Stop at the first failed check | Collect every exception | The reviewer sees the whole picture once (D-003) |
| A `billed_qty` counter on each PO line | Append-only ledger | That's how accounting works: provable balances, full history (D-021) |
| Render / Railway for the API | Vercel only | Render's free tier sleeps (≈1 min cold start when a grader clicks); Vercel doesn't (D-020) |
| A background worker for the pipeline | Pipeline inside the SSE request, saved to the DB | No worker on serverless; DB-backed stages give replay/resume for free (D-017) |
| Fixed % tolerance | min(2%, ₹500) | A % alone allows large overcharges on big invoices (D-010) |
| Store only the AI's JSON | Key columns + full JSON | Query and constrain what matters, keep everything for audit (D-022) |
