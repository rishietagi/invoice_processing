# 7-Day Plan & Progress

Window: **Tue 22 Dec → Mon 28 Dec 2026**. Christmas falls on Day 4, so adjust if needed.
Status key: ⬜ not started · 🟨 in progress · ✅ done

| Day | Date | Phase(s) | Exit criteria | Status |
|---|---|---|---|---|
| 1 | Tue 22 | P1 process map · P2 edge cases · P3 stack | Docs in repo, edge cases chosen, stack chosen, PS-1 email sent to coordinator | ✅ P1–P4 done, PS-1 email sent, Day 2 setup done early |
| 2 | Wed 23 | Scaffold ✅ · DB schema + seed ✅ · Gemini smoke test ✅ (D-027) · ~~skeleton deploy~~ (moved to Phase 8, D-026) · **start Phase 5** | Gemini returns a structured extraction from a real PDF | ✅ done early on Day 1 |
| 3 | Thu 24 | P5 happy path end to end (S0–S10) + stage streaming | Real PDF → Approve on the live link | ⬜ |
| 4 | Fri 25 | P6 edge cases one at a time + their test PDFs | Each edge case triggers its intended verdict | ⬜ |
| 5 | Sat 26 | P7 UI: live run view + dashboard (CFO-clean); D-004 resolve action if on track | Full demo flow clickable | ⬜ |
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
- [ ] P5: Happy path end to end
  - [x] 5.1 Reading (S0–S2): intake, pdfplumber, Gemini extraction with timeout + fallback
  - [x] 5.2 Checking + deciding (S3–S8): rule functions + 67 tests; happy path → APPROVE (D-030)
  - [ ] 5.3 Running + recording (S9–S10, API, SSE)
  - [ ] 5.4 End to end: happy-path invoice → Approve
- [ ] P6: Edge cases, one at a time
- [ ] P7: UI (live run view + dashboard)
- [ ] P8: Test data (invoice PDFs + PO/vendor data)
- [ ] P9: Deploy, demo script, rehearsal, video

## Cut list (if behind, cut in this order)
1. D-004 human resolve action
2. Dashboard charts (keep the table + filters)
3. 4th edge case (keep at least 2)
