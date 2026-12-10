# Code Generation Plan: U3 Planner, Router and Memory

This plan is the single source of truth for this code generation. It combines the U3 functional design, light NFR design and code plan approvals into one gate (user decision, Question 2).

## Context

- **Stories**: US-01, US-02, US-07, US-09, MS-02. Routing for US-12, 13, 15, 16.
- **Includes** the U0 pieces U3 cannot run without: settings, LLM wrapper, errors, tracing, shared models, database connection, migration and read-side repositories.
- **Excludes**: Streamlit, Docker, ingestion, solver, checker, PDF pipeline, the summarizer (README section 8), the 50-message evaluation suite.
- **Depends on, as contracts**: U2 (`check_prereqs`, `check_requirements`, `solve_with_checks`) and U4 (`search_materials`, `extract_deadlines`, `export_ics`, `citations.validate`). Until built, they return `unavailable`.

## Changes to the approved design

| # | Change | Why | Who should know |
|---|---|---|---|
| 1 | `AgentContext` and `ToolError` move to `app/models/agent.py` | Tools need them, but rule R5 bans tools importing agents | All |
| 2 | `.env` variable `TERM` becomes `COURSE_TERM` | Every shell already sets `TERM` (for example `xterm-256color`), which would override the course term | Arjun, Elise |
| 3 | `solve_schedule` takes flat arguments, converted to `ConstraintChanges` in Python | The `ollama` library drops nested and optional types from tool schemas | Arjun |
| 4 | `solve_with_checks(interpretation, changes, ctx)` takes `AgentContext` instead of `SessionState` | Tools only receive the context | Arjun |
| 5 | New error kind `unavailable` | Unbuilt tools must say so | Arjun, Sai |
| 6 | `search_courses` uses keyword, course-code and tag search for now | Semantic search needs embeddings that ingestion will write | Arjun |
| 7 | `ask_course_info` carries a scope, and catalog questions go to the planner | Question 3 | Sai, Elise |

## Approval

Approved 2026-12-10 with the condition that the implementation stays consistent with the later steps. See `u3-planner-router-memory/functional-design/later-step-consistency.md`.

## Steps

- [x] **Step 1. Project setup.** `pyproject.toml`, `uv.lock`, `.env.example`, `app/__init__.py` files
- [x] **Step 2. Foundation.** `app/config.py`, `errors.py`, `tracing.py`, `llm.py`
- [x] **Step 3. Shared models.** `app/models/`: `courses`, `derived`, `planning`, `materials`, `events`, `agent`, `chat`
- [x] **Step 4. Database.** `app/db/`: `connection`, `migrate`, `migrations/0001_foundation.sql`, `courses_repo`, `sessions_repo`, `traces_repo`
- [x] **Step 5. State.** `app/state.py`
- [x] **Step 6. Tools.** `app/tools/`: `ownership` and `courses` working; `prereqs`, `requirements`, `planning`, `solve_tool`, `materials`, `deadlines`, `export`, `citations` as contracts (MS-02)
- [x] **Step 7. Agent loop.** `app/agents/loop.py` (MS-02)
- [x] **Step 8. Router.** `app/router.py` (US-02, US-07, US-12)
- [x] **Step 9. Agents.** `app/agents/planner.py`, `app/agents/materials.py` (US-02, US-07, US-12)
- [x] **Step 10. Service.** `app/service.py`: `handle_message`, `set_completed_courses`, `solve_confirmed`, `apply_changes`, `keep_schedule` (US-01, US-09)
- [x] **Step 11. Fakes and fixtures.** `tests/fakes/`, `tests/fixtures/catalog/` (about 20 illustrative courses), `tests/strategies.py`
- [x] **Step 12. Unit, property and import-boundary tests.** `tests/foundation/`, `tests/planner/`
- [x] **Step 13. Database tests** in a throwaway schema
- [x] **Step 14. Live tests and a terminal chat** for trying it with Ollama: `tests/live/`
- [x] **Step 15. Verify.** `pytest`, `ruff`, `mypy` clean
- [x] **Step 16. Documentation.** `aidlc-docs/construction/u3-planner-router-memory/code/summary.md`, including how teammates fill each contract

## Done when

- Tests, `ruff` and `mypy` pass.
- Demo steps 2 and 8 route and dispatch correctly with the fake model, and have live tests for a machine with Ollama. The live tests are written but have not been run.
