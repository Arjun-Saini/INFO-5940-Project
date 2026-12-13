# AI-DLC State Tracking

## Project Information
- **Project Name**: CoursePilot
- **Project Type**: Greenfield
- **Start Date**: 2026-11-24T11:35:03Z
- **Current Stage**: CONSTRUCTION, U3 Planner, Router, Memory: connect the real solver and finish Tier 1 (code in progress)

## Workspace State
- **Existing Code**: Yes, since 2026-12-10 (`app/`, `tests/`): U3 and the U0 pieces it needs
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
| Security Baseline | Yes. N/A: 02, 06, 07, 08, 12, 14. Adapted for local use: 01, 03, 04. Fully enforced: 05, 09, 10, 11, 13, 15 (clarification Q4:A) | Requirements Analysis |
| Resiliency Baseline | No | Requirements Analysis |
| Property-Based Testing | Partial (blocking: PBT-02, PBT-03, PBT-07, PBT-08, PBT-09; others advisory) | Requirements Analysis |

## Current Status
- **Lifecycle Phase**: CONSTRUCTION
- **Last Completed**: U2 Tier 1 code approved by the team (2026-12-13), including connecting the real solver. U0, U1 and U2 are merged into `main`
- **Next Stage**: The rest of U3, then U4, Tier 1 only, with three gates per unit. U5 and Build and Test come after. The U3 code review gate is still open (Saifei)
- **Status**: Resumed 2026-12-13 by the DATA owner to complete Tier 1 of U0 to U3. Three gates per unit: design, code plan, code review. Every approval is a team decision, and U0 needs at least one other reviewer. Requirement categories are deferred (DEC-28). The 5 requirements impact prompts are answered and applied (DEC-29 to DEC-31). Questions 7 to 13 are answered and applied (DEC-33 to DEC-39). The demo script uses checked FA26 data, except the exact schedules, which wait for the real solver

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
- [ ] Functional Design - EXECUTE (per unit, units with business logic)
- [ ] NFR Requirements - EXECUTE (minimal, once)
- [ ] NFR Design - EXECUTE (per unit, security-critical units)
- [ ] Infrastructure Design - SKIP (local Docker Compose fixed in technical-environment.md)
- [ ] Code Generation - EXECUTE
- [ ] Build and Test - EXECUTE

### 🟡 OPERATIONS PHASE
- [ ] Operations (PLACEHOLDER)

## Unit Progress (Construction)
Each coding-agent session reads this table first. Updates follow the one-at-a-time merge rule for `aidlc-docs/` (unit plan Q4 and Q5).

| Unit | Owner | Pass | Functional Design | NFR Requirements | NFR Design | Code Generation | Status |
|---|---|---|---|---|---|---|---|
| U0 Foundation | All (one integrator) | Tier 1 | Minimal (approved) | Project-wide (approved) | Yes (approved) | Approved | Complete |
| U1 Course Ingestion | DATA (+UX wk 1) | Tier 1 | Yes (approved) | — | Yes (approved) | Approved | Complete. Real FA26 CS data in `data/` |
| U1 Course Ingestion | DATA | Tier 2 | Update | — | Update | Yes | On hold until all Tier 1 work and Build and Test are done. Requirement categories deferred (DEC-28) |
| U2 Eligibility and Solver | DATA | Tier 1 | Yes (approved) | — | Skip | Approved | Complete. The real solver is connected |
| U2 Eligibility and Solver | DATA | Tier 2 | Update | — | Skip | Yes | On hold until all Tier 1 work and Build and Test are done. Requirement categories deferred (DEC-28) |
| U3 Planner, Router, Memory | PLAN | Tier 1 and refinement | Yes (approved) | — | Yes (approved, light) | Generated | Real solver connected, 19 of 19 live tests pass with it. Plan for the remaining work (`u3-real-solver-code-generation-plan.md`) approved 2026-12-13, code in progress. Branch `u3/real-solver` |
| U3 Planner, Router, Memory | PLAN | Tier 2 (+3) | Update | — | Light | Yes | Refinement and topic switching built. Remaining: summarizer, routing and memory evaluation suites (on hold until all Tier 1 work and Build and Test are done) |
| U4 Materials and Deadlines | MAT | Tier 1 | Yes | — | Yes | Yes | Not started. Adds the `DocumentMeta` and `EventAudit` models for the tables U0 creates |
| U4 Materials and Deadlines | MAT | Tier 2 | Update | — | Update | Yes | Not started |
| U5 UI and Evaluation | UX | Tier 1 | Skip | — | Skip | Yes | Not started |
| U5 UI and Evaluation | UX | Tier 2 | Minimal (evaluation harness) | — | Skip | Yes | Not started |
