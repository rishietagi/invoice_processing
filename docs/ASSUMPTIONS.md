# Assumptions

Where the brief is ambiguous, we make an assumption, record it here, and move on (as the brief's FAQ asks).
**Status:** `confirmed` means Rishi decided it explicitly. `default` means it was proposed and not objected to, and it is open to change.

| # | Ambiguity | Assumption | Status | Date |
|---|---|---|---|---|
| A-01 | 2-way (invoice ↔ PO) or 3-way (+ goods receipt / GRN) match? | **2-way match plus PO balance tracking.** This handles split invoices and over-billing without a GRN dataset. 3-way is named as the next step. Note that 2-way is also standard for services. See D-001. | confirmed | 2026-12-22 |
| A-02 | What decisions can the system make? | **Approve / Hold for review / Reject.** Reject only when certain the invoice must not be paid. Anything uncertain → Hold. See D-002. | confirmed | 2026-12-22 |
| A-03 | Stop at first failed check, or run all? | **Collect all exceptions.** Skip a check only when its input is missing, and say why. See D-003. | confirmed | 2026-12-22 |
| A-04 | Can a human resolve a Hold? | **Yes, lightweight.** Approve/Reject plus a mandatory note, stored in the audit trail. Also used to confirm a suggested PO (D-014). See D-004. | confirmed | 2026-12-22 |
| A-05 | Intake channel (brief says "all by email") | Upload a PDF in the UI, with sample files one click away. Email ingestion is a named limitation and next step. | default | 2026-12-22 |
| A-06 | Where POs and vendors live ("a spreadsheet") | Seeded PO master and vendor master in the DB, loaded from CSV. Read-only in the UI. The vendor master holds GSTIN(s), aliases, bank account + IFSC, and status. The PO master holds lines, status and an `is_recurring` flag. | default | 2026-12-22 |
| A-07 | Tolerance values | Overcharge per line > **min(2% of PO line value, ₹500)** → Hold. Up to 10% under-billing → Approve with a note; more → Hold. Values live in config. See D-010. | default | 2026-12-22 |
| A-08 | What counts as a duplicate | GSTIN-first vendor identity. Exact = same vendor + normalised number + same total → Reject. Suspected = same total + same PO within 30 days (non-recurring), or same service period (recurring) → Hold. Compared only against Approved/Held invoices. See D-009. | default | 2026-12-22 |
| A-09 | Tax | **GST** (CGST+SGST or IGST). POs are net of tax. Tax is checked for arithmetic and a plausible slab rate (in config). PO matching compares net amounts. See D-015. | default | 2026-12-22 |
| A-10 | Currency | **INR only.** A non-INR invoice → Hold. No FX conversion. See D-015. | default | 2026-12-22 |
| A-11 | Implied PO reference | **No PO number → always Hold** ("No PO, no pay"). The system suggests ranked candidate POs with evidence, and a reviewer confirms with one click. It never auto-pays against an inferred PO. See D-014. *(Replaces the earlier default "auto-link if one strong candidate".)* | default | 2026-12-22 |
| A-12 | Mandatory fields | Vendor, invoice number, invoice date, total, and line items or a bundled amount. Missing or low-confidence → Hold (never Reject). | default | 2026-12-22 |
| A-13 | What consumes PO balance | Only Approved invoices, including human-approved Holds. The ledger tracks quantity **and** value. Held invoices show as "pending" info but reserve nothing. The ledger is re-checked at human approval. See D-012. | default | 2026-12-22 |
| A-14 | File scope | One invoice per PDF. Credit notes, multi-invoice PDFs and non-invoice documents are detected and sent to Hold. | default | 2026-12-22 |
| A-15 | When the LLM is "unsure" | Per-field confidence plus a check that the extracted value actually appears in the document's text. Below threshold → field flagged → verdict capped at Hold. Scans have no text layer, so they rely on confidence plus arithmetic checks (a named limitation). | default | 2026-12-22 |
| A-16 | Decision authority | Deterministic rules decide; the LLM never affects the verdict, including line-to-PO mapping (D-011). An approval limit (above ₹X needs a manager) is not in the chosen edge-case set. It's parked as a next step unless Rishi wants it in. | default | 2026-12-22 |
| A-17 | Bank details on the invoice | Compared with the vendor master by normalised exact match. Any difference → Hold, overriding a clean approval. Missing on the invoice → no flag. See D-013. | default | 2026-12-22 |
| A-20 | Invoice formats in test data | Two vendor layouts are rendered: "modern" (item codes, DD-MM-YYYY dates) and "classic" (no item codes, "Bill No." / "Your Order Ref." labels, dates like "05 Dec 2026"), plus scans of either. This exercises the brief's "different vendors format them differently". Real-world layouts vary far more; that's a named limitation. | default | 2026-12-23 |
| A-19 | Test data | The buyer is the fictional **Meridian Retail Pvt Ltd** (Karnataka, state code 29). Vendors are fictional, with checksum-valid GSTINs. Karnataka vendors → CGST + SGST; out-of-state vendors → IGST. **GST rates in the seed data are illustrative (18%), not HSN-accurate.** The rules check arithmetic and consistency with the PO line rate, not tax law. | default | 2026-12-22 |
| A-18 | Line matching | Deterministic cascade: item code → description similarity (single best candidate) → unmatched = Hold. A bundled invoice is matched on total. See D-011. | default | 2026-12-22 |
