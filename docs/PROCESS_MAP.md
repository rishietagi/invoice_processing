# Process Map: Invoice → PO Decision (PS-1)

*Phase 1 output. Design only, no code. Last updated: 2026-12-22.*

## 1. The problem in one paragraph
An AP clerk at a mid-size company opens hundreds of PDF invoices a month. For each one they find the purchase order in a spreadsheet, check that the numbers agree and decide whether to pay. Slow, repetitive work leads to expensive mistakes: **paying twice, paying more than was ordered, or paying a vendor nobody approved.** This process automates that clerk's judgment path. It reads a messy invoice (text PDF or scan), finds the PO (whether referenced explicitly or only implied), checks it against procurement rules, and outputs a decision a finance person can read and audit.

## 2. What the brief says is messy (and so must be handled)
- Different vendor layouts
- Clean text PDFs **and** scanned images
- Line items itemised **or** bundled
- Tax embedded **or** shown separately
- PO reference explicit **or** implied
- Missing invoice number, date or total
- One PO split across multiple invoices
- Amounts close but not exact (tolerances)

## 3. Three principles
1. **Fail closed.** An invoice is approved only with positive evidence from every check. Any error, gap or uncertainty becomes **Hold**, never a silent Approve.
2. **Rules decide; the LLM reads and writes.** Only two stages use the LLM: S2 (extract) and S9 (explain). The verdict (S8) is pure rules, and every rule records its name, threshold and the actual values it compared.
3. **Collect, don't short-circuit.** When a check fails, the remaining checks still run, so one Hold lists *every* problem. A check skips only when its input is missing, and the trail says "skipped because…".

## 4. The map

```
[Invoice PDF upload]
   │
 S0 INTAKE ── file hash, run created, file type/size/password check
   │            ✗ not a PDF / corrupt / encrypted → HOLD "cannot read file"
 S1 READ DOCUMENT ── text layer? → text  |  no text → scanned → image path
   │            ✗ unreadable / blank → HOLD
 S2 EXTRACT (LLM) ── structured JSON: vendor, tax ID, invoice #, dates, PO ref,
   │                  currency, lines (desc/qty/unit/amount), subtotal, tax, total
   │                  + per-field confidence + source snippet
   │            ✗ API error / bad JSON → retry once → HOLD "extraction failed"
 S3 VALIDATE EXTRACTION (rules) ── required fields, line math, subtotal+tax=total,
   │                  date sanity, confidence ≥ threshold, value appears in text
   │            ◆ flags carried forward; verdict can be at most HOLD
 S4 VENDOR CHECK ── GSTIN, then normalised name/alias vs vendor master
   │                 + bank account/IFSC vs vendor master (EC-E)
   │            ◆ unknown → HOLD · blocked → REJECT · inactive → HOLD
   │            ◆ bank details differ → HOLD (overrides a clean result)
 S5 DUPLICATE CHECK ── vs prior Approved/Held invoices (EC-A, D-009)
   │            ◆ exact dup (GSTIN + number + total) → REJECT
   │            ◆ same number/diff total · suspected · same service period → HOLD
 S6 PO MATCH ── explicit ref → lookup
   │            ◆ not found / closed / wrong vendor / non-INR → HOLD
   │            ◆ NO PO REF (EC-D) → HOLD + ranked suggested POs; reviewer confirms
 S7 RECONCILE ── line ↔ PO line (item code → description → unmatched);
   │              overcharge vs min(2%, ₹500); under-billing > 10%;
   │              qty & value vs OPEN amount on PO ledger (EC-C); GST math & rate
   │            ◆ outside tolerance / over open amount → HOLD (with variance shown)
 S8 DECIDE (rules) ── any REJECT rule → REJECT; any HOLD rule → HOLD;
   │                   all checks positively passed → APPROVE
   │                   + in ONE transaction: verdict + (if approve) lock PO lines, re-check
   │                     balance, post ledger (D-031) ◆ balance changed / twin approved → HOLD
 S9 EXPLAIN (LLM) ── plain-English summary of the rule results (numbers grounded in facts)
   │            ✗ LLM fails or invents a number → template text. Never changes the verdict.
 S10 RECORD ── run marked complete; reports ledger entries posted
   ▼
[Decision card: verdict · rules triggered with values · next action/owner · full trail]
        │
        └─ HOLD → (stretch) human reviewer resolves: Approve/Reject + mandatory note → audit trail
```

Legend: **✗** = technical failure point · **◆** = business decision point

## 5. Stages in plain language

| Stage | What it does | Who does it | If it goes wrong |
|---|---|---|---|
| S0 Intake | Accepts the file, fingerprints it (hash), opens a run record | Code | Bad file → Hold, with the reason |
| S1 Read | Detects whether the PDF has real text or is a scan | Code | Blank/unreadable → Hold |
| S2 Extract | Reads the invoice into a fixed set of fields, each with a confidence score | **LLM (Gemini)** | Retry once, then Hold |
| S3 Validate | Checks the extraction makes sense: required fields, arithmetic, dates, and that values really appear in the document | Code | Flags cap the verdict at Hold |
| S4 Vendor | Is this a known, approved vendor? | Code | Unknown → Hold; blocked → Reject |
| S5 Duplicate | Have we seen this invoice before? | Code | Exact → Reject; probable → Hold |
| S6 PO match | Which PO does this bill against? | Code | No clear PO → Hold |
| S7 Reconcile | Do prices, quantities and totals fit the PO and what's left on it? | Code | Outside tolerance → Hold, with the variance shown |
| S8 Decide | Combines all rule results into one verdict | Code | n/a (pure rules) |
| S9 Explain | Writes a plain-English summary of *why* | **LLM (Gemini)** | Template text; never changes the verdict |
| S10 Record | Saves everything and updates the PO balance on approval | Code | n/a |

## 6. Outputs per run
- **Verdict:** Approve / Hold / Reject
- **Reason codes:** each rule that fired, with its threshold and the actual values
- **Extracted data:** each field with its confidence score
- **PO match:** the PO number, whether it was matched explicitly or inferred, and line-level variances
- **Plain-English explanation**
- **Recommended next action:** e.g. "Ask vendor for a corrected invoice" or "Buyer to confirm price change"
- **Per-stage status and timestamps:** these drive the live run view

## 7. Edge cases (Phase 2, see D-008)

| ID | Scenario | Stage that catches it | Verdict | What the AP team sees |
|---|---|---|---|---|
| Happy (01) | Clean invoice, one line 1% over the PO price | S7 | **Approve** | "Pens ₹121.20 vs PO ₹120.00 (+1%). Overcharge ₹60 within tolerance (limit ₹120)" |
| EC-A (02) | Same invoice re-sent as "INV42" instead of "INV-0042" | S5 | **Reject** | "'INV42' is the same as 'INV-0042' already APPROVED in RUN-0001 (same vendor, same total)" |
| EC-A (03) | Different number "AOS/2026/118", 3 days later, same total + PO | S5 | **Hold** | "Suspected duplicate: same vendor, same PO and same total as INV-0042… different number" |
| EC-C (04→05) | Split 1 (60 laptops + 60 bags) approves; split 2 (60 + 40) overruns | S7 | Approve → **Hold** | "PO-4472 line 1: 100 ordered, 60 already billed (40 still open), this invoice bills 60 → 20 over" |
| EC-D (06) | Image-only scan, no PO number, no item codes | S6 | **Hold** + suggestion | "No PO, no pay. Suggested: PO-4474 (strong match: 2/2 lines, rates within tolerance, quantities within open balance)" |
| EC-E (07) | Perfect invoice, but new bank account + "please update your records" note | S4 | **Hold** | "Account ••••4821 vs ••••7730 on file; IFSC YESB… vs ICIC…. Call +91 80 5550 0505 (number ON FILE, not on this invoice)" |

## 8. AP-manager sanity check
| An AP manager asks… | Our answer |
|---|---|
| "Can it pay the same invoice twice?" | No. The duplicate check runs before any approval, compares against already-approved invoices, and catches near-duplicates (reformatted invoice numbers, same amount and date). |
| "What if it misreads a number?" | Low confidence, or a value not found in the source document, means Hold. It never guesses. |
| "Vendor split the PO across 3 invoices?" | We track how much of each PO line is already invoiced; an invoice can only consume what's left. |
| "Where's my audit trail?" | Every stage, input, rule and value is stored for every run. |
| "What about fraud, like changed bank details?" | Edge case EC-E: bank details are compared with the vendor master, and any mismatch holds the invoice even if everything else is perfect. |
| "Vendor forgot the PO number?" | Edge case EC-D: "No PO, no pay." The invoice is held, but the system suggests the likely PO and a reviewer confirms with one click. |
| "Does it handle scans?" | Yes. Gemini reads images natively, so scans use the same extraction path, with stricter checks (see ASSUMPTIONS #15). |
| "Who has the final say on a Hold?" | A human reviewer, who resolves it in the UI with a mandatory note (stretch item, D-004). |
