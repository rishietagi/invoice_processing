# LOG: Session Handoff

> **Read this first in any new conversation.** It's enough to resume without the old chat.
> Then read, in order: `PLAN.md` (progress) → `DECISIONS.md` (what's decided and why) → `ASSUMPTIONS.md` → `PROCESS_MAP.md`.
> The brief is `asa-case-study (1).pdf` (Zamp AI Solutions Associate case study; we chose **PS-1: invoice PDF → PO decision**).

---

## Current state (overwrite this section each step)
- **Phase:** 1 (Map the process). Docs written; interview-prep close-out pending.
- **Next action:** Rishi answers the Phase 1 interview questions below, Claude gives feedback, then we start **Phase 2: Edge cases** (Rishi proposes, Claude challenges, pick 2–4, each tied to a money or control risk).
- **Open questions waiting on Rishi:** Phase 1 interview answers.
- **Code status:** No application code yet.
- **How to run locally:** n/a yet.

## Working rules (standing)
- **How we work:**
  - Explain before building.
  - Give 2–3 options with trade-offs and a recommendation, then **wait for Rishi's call**.
  - Work in small steps, with a recap after each, framed for a finance buyer.
  - Ask 1–2 interview questions at the end of each phase.
- **Core principle:** the LLM only extracts data and writes explanations; deterministic rules make every decision. Fail closed to Hold.
- **No git commands.** No `init`, `add`, `commit` or `push`. Rishi handles all git.
- **Keep updated:**
  - `DECISIONS.md` and `ASSUMPTIONS.md` as decisions are made
  - `PLAN.md` for progress
  - this `LOG.md` at the end of every step
- **Stack fixed so far:**
  - Next.js + TypeScript + Tailwind + shadcn/ui frontend. Use Claude's frontend skills.
  - Gemini as the LLM (`GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`, server-side only).
- **Don't over-engineer.** Be honest about limitations.

## Decisions so far (details in DECISIONS.md)
- D-001: 2-way match + PO balance tracking
- D-002: Approve / Hold / Reject (Reject only when certain)
- D-003: Collect all exceptions, don't short-circuit
- D-004: Human resolve of Holds (lightweight, stretch for Day 5–6)
- D-005: Fail closed
- D-006: Next.js + TS + Tailwind + shadcn/ui
- D-007: Gemini, with native PDF/image input; model configurable
- **Open for Phase 3:** backend (FastAPI vs Next API routes), DB (Postgres vs SQLite vs DuckDB), streaming (SSE vs polling), deployment.

## Pending: Phase 1 interview prep
- **Q1:** "Why does your system ever auto-approve? Wouldn't an AP team feel safer if a human saw everything?"
- **Q2:** "You chose a 2-way match. What risk does that leave open, and how would you explain that gap to a CFO?"

---

## Session history (append-only)

### 2026-12-22, Session 1
- Read the brief. Summarised PS-1 and listed 16 ambiguities with defaults.
- Rishi confirmed D-001 to D-004 and fixed the frontend stack (D-006) and Gemini (D-007).
- Created: `.gitignore`, `.env.example`, `PROCESS_MAP.md`, `ASSUMPTIONS.md`, `DECISIONS.md`, `PLAN.md`, `LOG.md`.
- Reminder for Rishi: email the hiring coordinator with the subject "ASA Case Study — Rishi — PS-1" (Day 1 requirement).
