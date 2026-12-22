# 7-Day Plan & Progress

Window: **Tue 22 Dec → Mon 28 Dec 2026**. Christmas falls on Day 4, so adjust if needed.
Status key: ⬜ not started · 🟨 in progress · ✅ done

| Day | Date | Phase(s) | Exit criteria | Status |
|---|---|---|---|---|
| 1 | Tue 22 | P1 process map · P2 edge cases · P3 stack | Docs in repo, edge cases chosen, stack chosen, PS-1 email sent to coordinator | ✅ P1–P4 done, PS-1 email sent, Day 2 setup done early |
| 2 | Wed 23 | Scaffold ✅ · DB schema + seed ✅ · Gemini smoke test ✅ (D-027) · ~~skeleton deploy~~ (moved to Phase 8, D-026) · **start Phase 5** | Gemini returns a structured extraction from a real PDF | ✅ done early on Day 1 |
| 3 | Thu 24 | P5 happy path end to end (S0–S10) + stage streaming | Real PDF → Approve (live link moved to P8, D-026) | ✅ done early on Day 1 |
| 4 | Fri 25 | P6 edge cases one at a time + their test PDFs | Each edge case triggers its intended verdict | ✅ done early on Day 1 |
| 5 | Sat 26 | P7 UI: live run view + dashboard (CFO-clean); D-004 resolve action if on track | Full demo flow clickable | ✅ done early on Day 1 (incl. redesign + review UI) |
| 6 | Sun 27 | Hardening (fallbacks, cold starts, rate limits), polish, demo script, rehearse | 3 clean rehearsal runs in a row | ⬜ |
| 7 | Mon 28 | Record the 5-min video, final checks, submit | Link + video sent | ⬜ |

## Phase checklist
- [x] P1: Map the process (`PROCESS_MAP.md`, `ASSUMPTIONS.md`, `DECISIONS.md` D-001–D-007)
- [x] P1 close-out: interview prep Q&A
- [x] P2: Design edge cases (EC-A, EC-C, EC-D, EC-E; D-008 to D-015)
- [x] P2 close-out: interview prep Q&A
- [x] P3: Architecture & stack (D-016 to D-020: FastAPI, SSE, Neon Postgres, Gemini + pdfplumber, Vercel-only)
- [x] P3 close-out: interview prep Q&A

## Parked ideas (only if time; name them as next steps in the demo)
- Reviewer corrects a misread field (with a note), then the rules re-run
- Blind second Gemini read on scans: two independent reads must agree (costs quota)
- Approval limit (above ₹X needs a manager), see A-16
- [x] P4: Data model (DATA_MODEL.md; D-021 to D-025)
- [x] P4 close-out: interview prep Q&A (→ INTERVIEW_PREP.md)
- [x] P5: Happy path end to end
  - [x] 5.1 Reading (S0–S2): intake, pdfplumber, Gemini extraction with timeout + fallback
  - [x] 5.2 Checking + deciding (S3–S8): rule functions + 67 tests; happy path → APPROVE (D-030)
  - [x] 5.3 Running + recording (pipeline, API, SSE, grounded explanation, race test) (D-031)
  - [x] 5.4 End to end: clean RUN-0001 happy path → APPROVE (37.8 s locally)
- [x] P5 close-out: interview prep Q&A
- [x] P6: Edge cases. Final live run, 01→07: each stopped by exactly its intended rule
- [x] P6 close-out: interview prep Q&A
  - [x] EC-A disguised duplicate (02 → Reject, 03 → Hold) + recurring-PO rules
  - [x] EC-C split invoices overrun (04 → Approve, 05 → Hold)
  - [x] EC-D scanned invoice, no PO → Hold + suggested PO-4474 (lite model read the scan 100% correctly)
  - [x] EC-E bank details changed → Hold (+ GST half-rate rule fix found live) (D-033)
- [x] P7: UI "Stamp & ledger" (D-034): check page + sample picker, live run view with stamp, review panel, History (review queue, tiles, reasons, table)
- [ ] P7 close-out: interview prep Q&A
- [ ] P8: Test data (invoice PDFs + PO/vendor data)
- [ ] P9: Deploy, demo script, rehearsal, video

## Cut list (if behind, cut in this order)
1. D-004 human resolve action
2. Dashboard charts (keep the table + filters)
3. 4th edge case (keep at least 2)
