# AI-DLC State Tracking

## Project Information
- **Project Name**: CoursePilot
- **Project Type**: Greenfield
- **Start Date**: 2026-11-24T11:35:03Z
- **Current Stage**: CONSTRUCTION complete; Build and Test run again 2026-12-16 on `388f0db`. OPERATIONS not started (team decision, 2026-12-16)

## Workspace State
- **Existing Code**: Yes, since 2026-12-10 (`app/`, `tests/`): U0 to U4, Tier 1, and U3 Tier 2
- **Programming Languages**: Python 3.12, SQL (PostgreSQL migrations)
- **Build System**: uv with `pyproject.toml` (hatchling) and `uv.lock`. Docker Compose for the app and database
- **Project Structure**: One Python package, `app/` (agents, db, models, tools, ui, router, service, startup), with `tests/`. The chat page is a placeholder. Course ingestion (`app/ingest/`) is built, with real FA26 CS data in `data/`
- **Reverse Engineering Needed**: No
- **Workspace Root**: /Users/arjun/Documents/Cornell/FA26/INFO 5940

## Code Location Rules
- **Application Code**: Workspace root (NEVER in aidlc-docs/)
- **Documentation**: aidlc-docs/ only
- **Structure patterns**: See code-generation.md Critical Rules

## Input Documents
- `vision.md`: product vision, journeys, MVP scope, success metrics, open questions
- `technical-environment.md`: stack, deployment model, testing rules, prohibited libraries, security basics (treated as constraints)
- `README.md`: project proposal with planned techniques, tools, timeline (final deadline December 16)

## Extension Configuration
| Extension | Enabled | Decided At |
|---|---|---|
| Security Baseline | Yes. N/A: 02, 06, 07, 14. Adapted for local use: 01, 03, 04, and since 2026-12-16 08 and 12 (accounts, DEC-42). Fully enforced: 05, 09, 10, 11, 13, 15 (clarification Q4:A) | Requirements Analysis; 08 and 12 changed by the direct edits change plan, Q2:A |
| Resiliency Baseline | No | Requirements Analysis |
| Property-Based Testing | Partial (blocking: PBT-02, PBT-03, PBT-07, PBT-08, PBT-09; others advisory) | Requirements Analysis |

## Current Status
- **Lifecycle Phase**: CONSTRUCTION
- **Last Completed**: Build and Test, run again 2026-12-16 on `main` `388f0db`. Every unit's approved stages are done and merged into `main`
- **Next Stage**: none. OPERATIONS not started (team decision, 2026-12-16). Open: the dark-mode defect, and the requirements impact decisions of 2026-12-16 (FR-PLN-08 and US-10, FR-SEL-04 wording, the demo script note on US-07 and US-13)
- **Status**: All units merged into `main`. Three gates per unit: design, code plan, code review. Every approval is a team decision. Requirement categories are deferred (DEC-28). Questions 7 to 13 and the requirements impact prompts are answered and applied (DEC-29 to DEC-39). The demo script uses checked FA26 data, including the exact schedules.

## Remaining Tier 1 Work
The next session starts at the first unchecked item. Final deadline: December 16, 2026.

- [x] U0 Foundation
- [x] U1 Course Ingestion
- [x] U2 Eligibility and Solver
- [x] U3 Planner, Router, Memory
- [x] **U4 gate 1, design.** Approved by the team 2026-12-15 (D1 to D9). Functional design and NFR design, written to `aidlc-docs/construction/u4-materials-and-deadlines/`. Ask the team which syllabus the demo uses (`cs3780-syllabus.pdf` in the demo script)
- [x] U4 gate 2, code generation plan. Approved 2026-12-15. Commit it to a new branch from `main`
- [x] U4 gate 3, code review. Approved 2026-12-15. Merged into `main` 2026-12-15 (pull request 1, `68d1866`). Container check done 2026-12-15 on Elise's Mac: the image built from the merged code starts, applies all four migrations, loads 76 courses and reaches Ollama. Google Calendar import (plan step 15): succeeded, 2026-12-16
- [x] U5 UI and Evaluation, Tier 1: code plan and code review (no design stage). Approved 2026-12-15. Merged into `main` 2026-12-15 (pull request 2, `f1ad9af`). Still open: review of D1
- [x] **Direct edits of 2026-12-15** (commits `c52a05c`, `e43de91`, `9da5887` on `main`, no pull request): change plan approved 2026-12-16, design documents updated 2026-12-16 (DEC-40 to DEC-49)
- [x] Direct edits code plan: approved 2026-12-16 (with the wider sidebar, Q11:A), code generated 2026-12-16
- [x] Direct edits code review: approved 2026-12-16 (Saifei)
- [x] Team review of the direct edits and the course edits design. Done 2026-12-16: the team reviewed `1a2b608`, `6b1e256` and `79e9575` directly on `main`; the `docs/direct-edits` pull request is no longer needed. **Deviation (kept on record):** the direct edits code and the course edits design were committed straight to `main` and pushed (`1a2b608`, `6b1e256`, 2026-12-15 23:14 and 23:24 ET), not through the `docs/direct-edits` pull request of change plan Q9:A and course edits code plan Q1:A. The course edits code followed the same way (`79e9575`, 2026-12-15 23:49 ET, pushed). No teammate has reviewed them yet
- [x] Course edits: design approved 2026-12-16, documents updated (DEC-50 to DEC-52, FR-SEL-04, US-26, BR-30 to BR-34)
- [x] Course edits: clarification Question 1 answered A (BR-35)
- [x] Course edits: code plan approved 2026-12-16 (Q1:A), code generated 2026-12-16
- [x] Course edits: code review (gate). Approved by the team 2026-12-16, including the use of the checker and G1 to G7
- [x] Team confirms the direct edits answers (Q1 to Q10) and DEC-46. Done 2026-12-16, directly on `main` (no pull request)
- [x] Sidebar in narrow windows (DEC-40, DEC-49, FR-UI-01): fixed 2026-12-16, 940 tests pass. Browser check at a narrow width still to do
- [x] Build and Test: run again 2026-12-16 on `main` `388f0db`. See `construction/build-and-test/build-and-test-summary.md`
- [x] Demo step 14, Google Calendar import: done by hand, succeeded (reported by the team, 2026-12-16)
- [ ] Defect: Streamlit's dark mode leaks into the light themes on computers in dark mode (found 2026-12-16 in Build and Test), not fixed
- [x] Decide on Tier 2 for U1 to U3. Mark what stays unbuilt as deferred in `requirements.md` and `stories.md`. Done 2026-12-16 (DEC-48)

**Notes for U4**
- The functions to fill in are listed under "For teammates" in `construction/u3-planner-router-memory/code/summary.md`. Until then they answer `unavailable`.
- Add the `DocumentMeta` and `EventAudit` models. The tables already exist (U0).
- Add `pymupdf` and `icalendar` to `pyproject.toml`, and run `pip-audit` again.
- Fill in the syllabus text, dates and pages in steps 7 to 14 of the demo script in `stories.md`, from the chosen syllabus. Ask the team before editing that file (team standing rule 1).
- To see the app work without a UI: `uv run python -m tests.live.chat`.

## Stage Progress
### 🔵 INCEPTION PHASE
- [x] Workspace Detection
- [ ] Reverse Engineering (SKIPPED: greenfield)
- [x] Requirements Analysis (approved 2026-11-24T12:09:38Z)
- [x] User Stories (approved 2026-11-24T12:24:23Z: 4 personas, 22 user stories + 3 misuse stories)
- [x] Workflow Planning (approved; see inception/plans/execution-plan.md)
- [x] Application Design (approved 2026-11-24T12:39:07Z)
- [x] Units Generation (approved 2026-11-24T12:45:16Z)

### 🟢 CONSTRUCTION PHASE
- [x] Functional Design - EXECUTED for U0 (minimal), U1, U2, U3, U4 and the course edits; skipped for U5 Tier 1
- [x] NFR Requirements - EXECUTED once, project-wide (U0)
- [x] NFR Design - EXECUTED for U0, U1, U3 (light) and U4; skipped for U2, U5 and the edits
- [ ] Infrastructure Design - SKIPPED (local Docker Compose fixed in technical-environment.md)
- [x] Code Generation - EXECUTED and approved for U0 to U5 Tier 1, U3 Tier 2, the direct edits, the course edits and the sidebar fix
- [x] Build and Test - EXECUTED again 2026-12-16 on `388f0db`: build from nothing, 987 of 987 unit and database tests (after one test fix), 47 of 47 live, scans clean, demo steps 1 to 13 pass (step 8 partly), sidebar check passes, step 14 (by hand) succeeded. **Approved by the team 2026-12-16.** Open: the dark-mode defect. See `construction/build-and-test/build-and-test-summary.md`

### 🟡 OPERATIONS PHASE
- [ ] Operations (PLACEHOLDER) - NOT STARTED, by the team's decision of 2026-12-16

## Unit Progress (Construction)
Each coding-agent session reads this table first. Updates follow the one-at-a-time merge rule for `aidlc-docs/` (unit plan Q4 and Q5).

| Unit | Owner | Pass | Functional Design | NFR Requirements | NFR Design | Code Generation | Status |
|---|---|---|---|---|---|---|---|
| U0 Foundation | All (one integrator) | Tier 1 | Minimal (approved) | Project-wide (approved) | Yes (approved) | Approved | Complete |
| U1 Course Ingestion | DATA (+UX wk 1) | Tier 1 | Yes (approved) | — | Yes (approved) | Approved | Complete. Real FA26 CS data in `data/` |
| U1 Course Ingestion | DATA | Tier 2 | Update | — | Update | Yes | Not built. Deferred past December 16 (DEC-28, DEC-48) |
| U2 Eligibility and Solver | DATA | Tier 1 | Yes (approved) | — | Skip | Approved | Complete. The real solver is connected |
| U2 Eligibility and Solver | DATA | Tier 2 | Update | — | Skip | Yes | Not built. Deferred past December 16 (DEC-28, DEC-48) |
| U3 Planner, Router, Memory | PLAN | Tier 1 and refinement | Yes (approved) | — | Yes (approved, light) | Approved | Complete. Runs on the real solver and FA26 data, 29 of 29 live tests pass |
| U3 Planner, Router, Memory | PLAN | Tier 2 (+3) | Update (approved 2026-12-13 with the code plan) | — | Light (approved) | Approved 2026-12-16 | Complete (code review approved by the team 2026-12-16). Started early at Saifei's request. Summarizer, US-07 offer, US-05 planner side, evaluation runner and both suites built; 590 tests pass. Live tests and the evaluation run need Ollama. Workload ranking waits for U1 and U2 Tier 2. Cases need team review |
| U4 Materials and Deadlines | MAT | Tier 1 | Yes (approved 2026-12-15) | — | Yes (approved 2026-12-15) | Approved 2026-12-15 | Gate 2 (code plan): `construction/plans/u4-materials-and-deadlines-code-generation-plan.md`, approved 2026-12-15 with D10 to D16. Code generated 2026-12-15 (G1 to G11), code review approved 2026-12-15, merged into `main` 2026-12-15 (pull request 1, `68d1866`): `construction/u4-materials-and-deadlines/code/summary.md`. Container check done 2026-12-15. Google Calendar import by hand: succeeded, 2026-12-16. Plan: `construction/plans/u4-materials-and-deadlines-design-plan.md`. Adds migration 0401 (`anchor_overrides`, `documents.deadlines_extracted_at`). Requirements changes 1 and 2 (upload limits, re-uploads) approved and applied |
| U4 Materials and Deadlines | MAT | Tier 2 | Update | — | Update | Yes | Not built. Its items (FR-DL-05, `TODAY_OVERRIDE`) deferred (DEC-48); deadline editing and alerts came as direct edits |
| U5 UI and Evaluation | UX | Tier 1 | Skip | — | Skip | Approved 2026-12-15 | Complete, merged (pull request 2). Started 2026-12-15 on `u5/ui`. Plan: `construction/plans/u5-ui-and-evaluation-code-generation-plan.md`, questions answered 2026-12-15 (all A), 11 steps, approved 2026-12-15 (gate 2). Code generated and code review approved 2026-12-15 (gate 3), merged 2026-12-15: `construction/u5-ui-and-evaluation/code/summary.md` |
| U5 UI and Evaluation | UX | Tier 2 | Minimal (evaluation harness) | — | Skip | Yes | Questions asked 2026-12-15: `construction/plans/u5-tier2-code-generation-plan.md`. The trace viewer was built as a direct edit (DEC-46); the other suites and FR-EVAL-04 are deferred (DEC-48). DEC-46 confirmed by the team 2026-12-16 |
| Direct edits (U4, U5, accounts) | Saifei | 2026-12-15 | Recorded 2026-12-16 (U4 functional design, application design) | — | Skip | Done as direct edits; fixes in the code plan | Complete. Change plan, code plan, code and code review approved 2026-12-16; sidebar fix 2026-12-16 |
| Course edits (kept schedule) | Saifei (PLAN, checker from DATA) | Change | Approved 2026-12-16 | — | Skip | Approved 2026-12-16 | Complete. On `main` as `79e9575`, reviewed by the team directly |
