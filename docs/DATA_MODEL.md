# Data Model

*Phase 4 output. Decisions D-021 to D-025. Last updated: 2026-12-22.*
Postgres (Neon) via SQLAlchemy 2.0. Money is stored as `NUMERIC(14,2)` and quantities as `NUMERIC(14,3)`. Never float.

## 1. Overview

```
MASTER DATA (seeded from data/*.csv)        RUN RECORDS (one set per invoice processed)

vendors ──< vendor_gstins                   runs ──┬── invoices        (1:1: what was read)
   │                                               ├──< stage_results  (S0–S10: drives live view)
   └──< purchase_orders ──< po_lines               ├──< rule_results   (every rule evaluated)
                               │                   └──< review_actions (human resolution)
                               └──< ledger_entries >── runs
                                    (append-only: approved invoices draw down PO lines)
```

**Two kinds of data:**
- **Master data** is what the company knows before any invoice arrives (it stands in for the brief's "spreadsheet").
- **Run records** are everything that happened to one invoice.

The **ledger** joins them: every approved invoice draws down a PO line.

---

## 2. Master data

### `vendors`
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| vendor_code | text, unique | e.g. `V-001` |
| legal_name | text | |
| aliases | text[] | Other names the vendor uses ("Acme Pvt Ltd", "ACME Private Limited") |
| status | text | `active` · `inactive` · `blocked` |
| bank_account_number | text | Source of truth for payment (D-013) |
| bank_ifsc | text | |
| known_contact_phone | text | Shown in the EC-E Hold: "verify using this number, not the one on the invoice" |

### `vendor_gstins`
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| vendor_id | FK → vendors | |
| gstin | text, **unique** | One per state registration |
| state_code | text | The first 2 characters of the GSTIN |

### `purchase_orders`
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| po_number | text, unique | e.g. `PO-4471` |
| vendor_id | FK → vendors | |
| status | text | `open` · `closed` · `cancelled` |
| is_recurring | bool | Drives DUP-PERIOD instead of DUP-SUSPECT (D-009) |
| currency | text | `INR` |
| po_date | date | |
| buyer_name | text | Who to route price questions to |

### `po_lines`
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| po_id | FK → purchase_orders | unique (po_id, line_no) |
| line_no | int | |
| item_code | text, nullable | First step of the line-matching cascade (D-011) |
| description | text | Second step (similarity) |
| billing_basis | text | `quantity` (goods) or `value` (services, where quantity is meaningless) |
| quantity | numeric(14,3) | |
| uom | text | e.g. `pcs`, `hrs`, `month` |
| unit_price | numeric(14,2) | Net of GST |
| gst_rate | numeric(5,2) | |
| line_value | numeric(14,2) | quantity × unit_price |

**View `po_line_balances`:** ordered vs billed (sum of ledger entries) vs **open** amount, for both quantity and value. It's calculated, never stored.

---

## 3. Run records

### `runs`: one row per uploaded invoice
| Column | Type | Notes |
|---|---|---|
| id | serial PK | Displayed as **RUN-0001** |
| created_at / started_at / finished_at | timestamptz | |
| status | text | Technical lifecycle: `pending` · `running` · `completed` |
| locked_until | timestamptz | Run lock, so a reconnecting stream can't run the pipeline twice (D-020) |
| file_name | text | |
| file_hash | text, indexed | SHA-256, used by DUP-FILE |
| file_bytes | bytea | The original PDF. Capped at 4 MB (D-020) |
| file_size / page_count | int | |
| is_scanned | bool | Set at S1 |
| **system_verdict** | text | `approve` · `hold` · `reject`. **Written once, never changed** (D-023) |
| **final_outcome** | text | `approved` · `rejected` · `pending_review`. Changes only through review_actions |
| resolved_at | timestamptz | |
| explanation | text | Plain-English summary (S9) |
| explanation_source | text | `llm` or `template` (fallback) |
| next_action | text | e.g. "Verify bank change by phone with known contact" |
| related_run_id | FK → runs, nullable | Link to the earlier duplicate or retry |
| model_used | text | Which Gemini model did the extraction |

**Verdict → final outcome:**
- Approve → `approved` immediately
- Reject → `rejected` immediately
- Hold → `pending_review` until a reviewer acts

### `invoices`: what was read (1:1 with run)
These are key fields as columns (searchable by rules) plus the full extraction as JSON (D-022).

| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| run_id | FK → runs, unique | |
| document_type | text | `invoice` · `credit_note` · `other` |
| vendor_name_raw / vendor_gstin_raw | text | Exactly as read |
| vendor_id | FK → vendors, nullable | Resolved at S4 |
| vendor_match_method | text | `gstin` · `name` · `alias` · `none`. Reject requires `gstin` (D-009) |
| invoice_number_raw | text | |
| invoice_number_norm | text, indexed | Normalised, e.g. "INV-0042" → "INV42" |
| invoice_date / due_date | date | |
| po_reference_raw | text | |
| po_id | FK → purchase_orders, nullable | |
| po_match_method | text | `explicit` · `suggested` · `reviewer_confirmed` · `none` |
| currency | text | |
| subtotal / cgst / sgst / igst / tax_total / total | numeric(14,2) | |
| bank_account_raw / bank_ifsc_raw | text | Shown masked in the UI |
| service_period | text | For recurring POs (DUP-PERIOD) |
| is_approved | bool | Denormalised flag for the backstop index below |
| extraction | jsonb | The full schema output: line items, per-field confidence, grounding result, other_notes |

**DB backstop against paying twice:** a partial unique index on `(vendor_id, invoice_number_norm) WHERE is_approved`. Even if the code had a bug, the database refuses a second approved invoice with the same number from the same vendor.

### `stage_results`: drives the live run view
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| run_id | FK → runs | unique (run_id, stage_code) |
| stage_code / stage_name / seq | text / text / int | `S0` "Intake" … `S10` "Record" |
| status | text | `pending` · `running` · `passed` · `flagged` · `failed` · `skipped` |
| started_at / finished_at / duration_ms | | |
| summary | text | One line for the UI, e.g. "Matched PO-4471 (explicit reference)" |
| skip_reason | text | e.g. "Skipped: vendor not identified" (D-003) |
| output | jsonb | The stage's detailed output |

Written **before** it is streamed. A page refresh replays from here (D-017).

### `rule_results`: the audit trail
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| run_id | FK → runs, indexed | |
| stage_code | text | |
| rule_code | text, indexed | e.g. `DUP-EXACT`, `TOL-PRICE` (catalogue below) |
| outcome | text | `pass` · `info` · `hold` · `reject` · `skipped` |
| message | text | Human-readable: "Line 2: ₹2,200 vs ₹2,000 (+10%, limit 2%)" |
| evidence | jsonb | `{expected, actual, threshold, variance, …}` (named `evidence` because `values` is an SQL keyword) |

Because it's a separate table, the dashboard can show "top reasons for Hold" and filter by rule.

### `ledger_entries`: append-only PO draw-down (D-021)
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| po_line_id | FK → po_lines | |
| run_id | FK → runs | |
| entry_type | text | `invoice` or `reversal`. Rows are never updated or deleted |
| quantity / value | numeric | Reversals are negative |
| posted_by | text | `system` or the reviewer's name |
| note | text | |
| created_at | timestamptz | |

- unique (run_id, po_line_id, entry_type): the same invoice can never post twice.
- Posting locks the PO line (`SELECT … FOR UPDATE`), so two runs can't draw it down at the same moment.

### `review_actions`: human resolution (D-004, D-014)
| Column | Type | Notes |
|---|---|---|
| id | serial PK | |
| run_id | FK → runs | |
| action | text | `approve` · `reject` · `confirm_po` |
| reviewer_name | text, required | No login, a named limitation |
| note | text, **required** | |
| confirmed_po_id | FK → purchase_orders, nullable | For EC-D |
| created_at | timestamptz | |

---

## 4. Run lifecycle

```
upload ─► runs.status = pending
          SSE stream opens ─► acquire run lock ─► status = running
          S0 … S10, each stage: write stage_results (+ rule_results) ─► then stream it
          S8 sets system_verdict (once) ─► S10: if approve → post ledger, final_outcome = approved
          status = completed
          Hold ─► final_outcome = pending_review ─► reviewer action ─► approved / rejected
                  (approve re-runs the ledger check first, D-012)
Disconnect mid-run ─► reopening the stream resumes from the last completed stage.
Any technical failure ─► fail closed: system_verdict = hold, with the reason.
```

---

## 5. Rule catalogue (draft, finalised in Phase 5)

| Code | Stage | Fires when | Outcome |
|---|---|---|---|
| FILE-INVALID | S0 | Not a PDF / corrupt / encrypted / > 4 MB | hold |
| DUP-FILE | S0 | Same file hash as an Approved run | reject |
| DOC-UNREADABLE | S1 | Blank / unreadable | hold |
| EXT-FAILED | S2 | Gemini error or invalid output after retry + fallback | hold |
| EXT-NOT-INVOICE | S3 | document_type ≠ invoice | hold |
| EXT-MISSING-FIELD | S3 | A mandatory field is null (A-12) | hold |
| EXT-UNGROUNDED | S3 | A value isn't found in the text layer (text PDFs) | hold |
| EXT-MATH | S3 | Line math / subtotal + GST ≠ total | hold |
| EXT-FORMAT | S3 | GSTIN check digit / IFSC pattern / date invalid | hold |
| VEN-UNKNOWN / VEN-INACTIVE | S4 | Not in master / inactive | hold |
| VEN-BLOCKED | S4 | Blocked vendor (matched by GSTIN) | reject |
| BANK-MISMATCH | S4 | Bank details differ from master (EC-E) | hold |
| DUP-EXACT | S5 | GSTIN + normalised number + total match | reject |
| DUP-NUMBER-CONFLICT / DUP-SUSPECT / DUP-PERIOD / DUP-IN-QUEUE | S5 | See D-009 (EC-A) | hold |
| PO-MISSING | S6 | No PO reference; candidates suggested (EC-D) | hold |
| PO-NOT-FOUND / PO-CLOSED / PO-VENDOR-MISMATCH / CUR-MISMATCH | S6 | | hold |
| LINE-UNMATCHED | S7 | An invoice line matches no PO line | hold |
| TOL-PRICE | S7 | Overcharge > min(2%, ₹500) | hold |
| TOL-UNDER | S7 | More than 10% under PO price (≤ 10% → info) | hold / info |
| LEDGER-OVERRUN | S7 | Exceeds the open quantity or value (EC-C) | hold |
| TAX-RATE | S7 | GST rate not a valid slab or ≠ PO line rate | hold |
