# Assumptions

Where the brief is ambiguous, we make an assumption, record it here, and move on (as the brief's FAQ asks).
**Status:** `confirmed` means Rishi decided it explicitly. `default` means it was proposed and not objected to, and it is open to change.

| # | Ambiguity | Assumption | Status | Date |
|---|---|---|---|---|
| A-01 | 2-way (invoice ↔ PO) or 3-way (+ goods receipt) match? | **2-way match plus PO balance tracking.** We track how much of each PO line is already invoiced. This handles split invoices and over-billing without a goods-receipt dataset. 3-way is named as the next step. See D-001. | confirmed | 2026-12-22 |
| A-02 | What decisions can the system make? | **Approve / Hold for review / Reject.** Reject only when certain the invoice must not be paid (exact duplicate, blocked vendor). Anything uncertain → Hold. See D-002. | confirmed | 2026-12-22 |
| A-03 | Stop at first failed check, or run all? | **Collect all exceptions.** Run every check that still has its inputs; skip only when an input is missing, and say why. See D-003. | confirmed | 2026-12-22 |
| A-04 | Can a human resolve a Hold? | **Yes, lightweight.** A resolve action on held runs (Approve/Reject plus a mandatory note), stored in the audit trail. Built Day 5–6 only if on track. See D-004. | confirmed | 2026-12-22 |
| A-05 | Intake channel (brief says "all by email") | Upload a PDF in the UI, with sample files one click away for the demo. Email ingestion is a named limitation and next step. | default | 2026-12-22 |
| A-06 | Where POs and vendors live ("a spreadsheet") | Seeded PO master and vendor master in the DB, loaded from CSV. Read-only in the UI. | default | 2026-12-22 |
| A-07 | Tolerance values | Not given in the brief. Set in Phase 4 as config, not magic numbers. Starting point: unit price ±2% or ±fixed amount; quantity cannot exceed what's left on the PO line; totals checked arithmetically. | default | 2026-12-22 |
| A-08 | What counts as a duplicate | **Exact:** same vendor + normalised invoice number, or identical file hash. **Probable:** same vendor + same total + invoice date within N days. | default | 2026-12-22 |
| A-09 | Tax | POs are net of tax. Invoice tax is checked for arithmetic (subtotal + tax = total) and for a plausible rate. PO matching compares net amounts. | default | 2026-12-22 |
| A-10 | Currency | Each vendor and PO has a single currency. An invoice in a different currency is an exception. No FX conversion. | default | 2026-12-22 |
| A-11 | Implied PO reference | Search the vendor's open POs. Auto-link only if exactly one candidate matches strongly, and mark it "inferred". Otherwise Hold. | default | 2026-12-22 |
| A-12 | Mandatory fields | Vendor, invoice number, invoice date, total, and line items or a bundled amount. Missing or low-confidence → Hold (never Reject). | default | 2026-12-22 |
| A-13 | What consumes PO balance | Only Approved invoices (including human-approved Holds). | default | 2026-12-22 |
| A-14 | File scope | One invoice per PDF. Credit notes, multi-invoice PDFs and non-invoice documents are detected and sent to Hold. | default | 2026-12-22 |
| A-15 | When the LLM is "unsure" | Per-field confidence plus a check that the extracted value actually appears in the document's text. Below threshold → field flagged → verdict capped at Hold. For scans there's no text layer to check against, so we rely on confidence plus arithmetic checks (a named limitation). | default | 2026-12-22 |
| A-16 | Decision authority | Deterministic rules decide; the LLM never affects the verdict. An approval limit (e.g. above $X needs a manager) is a candidate rule, decided in Phase 2. | default | 2026-12-22 |
