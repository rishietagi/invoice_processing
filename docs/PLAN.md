# 7-Day Plan & Progress

Window: **Tue 22 Dec → Mon 28 Dec 2026**. **Submission = a live link + a 5-minute demo video** (the PS-1 email has been sent).
Status key: ⬜ not started · 🟨 in progress · ✅ done

| Day | Date | Planned | Status |
|---|---|---|---|
| 1 | Tue 22 | Process map, edge cases, stack, data model | ✅ plus scaffold, DB, Gemini test, happy path, all 4 edge cases, review UI (far ahead) |
| 2 | Wed 23 | Build | ✅ UI completed (History, POs, redesign), fresh samples 08–10, fixes; DB reset for the demo |
| 3 | Thu 24 | **Phase 8: Deploy** to Vercel (2 projects) + Neon; verify live | ✅ live + E2E tested (23 Dec); post-test fixes local, need push |
| 4 | Fri 25 | Phase 9: demo script + rehearsal on the live link | ⬜ |
| 5 | Sat 26 | Buffer: polish anything the rehearsal exposes | ⬜ |
| 6 | Sun 27 | Record the 5-minute video; final checks | ⬜ |
| 7 | Mon 28 | Submit link + video | ⬜ |

## Phase checklist
- [x] P1: Map the process (PROCESS_MAP.md, ASSUMPTIONS.md, D-001–D-007) + interview prep
- [x] P2: Edge cases (EC-A duplicate, EC-C PO overrun, EC-D scan with no PO, EC-E bank change; D-008–D-015) + interview prep
- [x] P3: Architecture & stack (D-016–D-020) + interview prep
- [x] P4: Data model (DATA_MODEL.md; D-021–D-025) + interview prep
- [x] P5: Happy path end to end (pipeline, rules, API, SSE; D-029–D-031) + interview prep
- [x] P6: Edge cases built and live-verified (D-032, D-033) + interview prep
- [x] P7: UI (D-034): home with edge-case section + samples, live run view with audit trail and evidence, review panel, History (invoices + POs)
  - [ ] P7 interview prep (optional; questions in INTERVIEW_PREP.md)
- [x] Test data: 10 sample PDFs (two layouts, two scans) + vendor/PO seed data (built alongside P5–P7)
- [ ] **P8: Deploy**: see LOG.md "Phase 8 plan". Prep done 23 Dec (D-035); Vercel setup + live check next
- [ ] **P9: Demo**: script, rehearsal order (reset DB → 01→07, then 08–10 or review flows), 5-minute video

## Parked ideas (name them as "next steps" in the demo)
- 3-way match with goods receipts (GRN)
- Email intake (mailbox listener) instead of upload
- Queue + always-on worker for production scale
- Reviewer corrects a misread field (with a note), then the rules re-run
- Blind second AI read on scans (two independent reads must agree)
- Approval limit (above ₹X needs a manager), A-16
- Thresholds editable in a UI (currently `policy.toml`)
