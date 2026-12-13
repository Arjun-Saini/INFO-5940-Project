# Code Generation Plan: U2 Eligibility and Solver, Tier 1

This plan is the single source of truth for this code generation. Design: `construction/u2-eligibility-and-solver/`, approved 2026-12-13. Plan approved by the team 2026-12-13.

## Context

- **Stories**: US-03 and US-04. Also the part of US-08 that names a cause one fact proves, and the solver side of US-07 (swap a section, keep the rest).
- **Depends on**: U0 (shared models, `ToolFailure`) and U1 (the FA26 catalog, prerequisite records, enrollment notes, forbidden overlaps).
- **Owns**: `app/tools/prereqs.py`, `solver.py`, `checker.py`, and `solve_with_checks` in `app/tools/planning.py`. No database tables.
- **Provides**: real results behind the two contracts U3 already calls, `prereqs.evaluate` and `planning.solve_with_checks`. Their signatures do not change.
- **Excludes**: topic pre-selection by level (DEC-38), copying `rejected` into the trace, and the demo script's exact schedules, all in the rest of U3. Showing enrollment notes is U5. Workload, full conflict analysis and the evaluation suite are Tier 2. Requirement categories are deferred (DEC-28), so `check_requirements` stays unavailable.

## Changes to shared contracts

| Change | Units affected |
|---|---|
| `PrereqStatus` and `CheckPrereqsOutput` move to `app/models/planning.py`. `app/tools/prereqs.py` still exports them | None. Imports keep working |
| New models `SolveProblem`, `CheckReport`, `EnrollmentNote` | None |
| `Schedule.enrollment_notes`, default empty (DEC-34) | U5 shows it |
| `SolveResult.rejected`, default empty (FR-ELG-08) | U3 adds it to the trace |
| New package `ortools` 9.15, from PyPI, with builds for macOS, Linux (Intel and ARM) and Windows. It needs an older `protobuf` (6.33 instead of 7.37), which Streamlit allows | All: run `uv sync` and rebuild the image |

## What this means for U3

The team approved point 2 with this plan (2026-12-13). Point 1 is decided at the U2 code review.

1. **Finishing these functions connects the real solver.** U3 already calls them, so the app starts using the real solver with no change to U3's code. Therefore `u2/solver` is not merged into `main` until Saifei approves the connection at the U2 code review.
2. **One U3 test changes.** `tests/planner/test_tools.py::test_unbuilt_tools_say_so` expects `check_prereqs` and `solve_schedule` to be unavailable. Those two lines are removed. No other U3 file changes.

Until U3 is finished, the interpretation panel still pre-selects high-level courses such as CS 6758.

## Steps

- [ ] **Step 1. Dependency.** `pyproject.toml`, `uv.lock` (add `ortools`). Confirm that the app and all current tests still pass with the older `protobuf`. *FR-ELG-03*
- [ ] **Step 2. Shared models.** `app/models/planning.py`: the changes above. *FR-ELG-05, FR-ELG-08, DEC-34*
- [ ] **Step 3. Eligibility.** `app/tools/prereqs.py`: three-valued evaluation with reasons, reported equivalents, cross-listed twins, one course (`evaluate`) and all courses (`evaluate_all`). *US-04, ELG-01 to 06, DEC-37, DEC-39*
- [ ] **Step 4. Separate checker.** `app/tools/checker.py`: SCH-01 to SCH-11, returning every violation. Written before the solver and from the rules only, so that it stays independent. *US-03, R4, NFR-COR-01*
- [ ] **Step 5. Solver.** `app/tools/solver.py`: candidates, hard constraints, cost order, up to three schedules, one time limit, repeatable results. *US-03, FR-ELG-03, 04, 06, 07, 10*
- [ ] **Step 6. Planning service.** `app/tools/planning.py`: `solve_with_checks` with proven causes, the checker on every schedule, conditions, enrollment notes, preferences met, labels, outcomes and logging. *US-03, US-04, US-07, US-08 (in part)*
- [ ] **Step 7. Test support.** Generators for small random catalogs and requests in `tests/strategies.py`. A simple second implementation of the rules and a try-every-combination solver in `tests/eligibility/`, sharing no code with the app. *PBT-07*
- [ ] **Step 8. Unit tests.** `tests/eligibility/`: every Tier 1 criterion of US-03 and US-04 that U2 owns. This includes one planted violation for each SCH rule, every proven cause, no invented cause, swaps, timeouts, the case where the checker rejects everything, and import rules (`ortools` only in `solver.py`, the checker imports only models). Update the U3 test named above. *US-03, US-04, NFR-TEST-05*
- [ ] **Step 9. Property tests.** Every property in `domain-entities.md`. *NFR-TEST-05(a) to (c), PBT-02, PBT-03*
- [ ] **Step 10. Real data.** Load the FA26 catalog into a temporary database and run:
  - The demo request, with topic courses selected as DEC-38 says, and the demo's section swap and "no Friday" variations
  - Compare each schedule's times and credits with the catalog by hand
  - Compare the prerequisite result of all 76 courses, for the demo student, with the catalog text
  - Record the solving times
- [ ] **Step 11. Run in the containers.** Rebuild the image and repeat the demo request there. Record the image size, then remove the containers and the image. *NFR-PERF-01*
- [ ] **Step 12. Run everything.** `pytest`, database tests, `pytest -m live`, `ruff`, `mypy`, `pip-audit`, `gitleaks`
- [ ] **Step 13. Documentation.** `construction/u2-eligibility-and-solver/code/summary.md`, README and `component-methods.md` if anything changed. Then the requirements impact check

## Done when

- The demo request on FA26 data returns three schedules with different courses, and all of them match the catalog when checked by hand.
- The solver never disagrees with trying every combination on small catalogs.
- Every planted violation is caught by the checker.
- No uncertain, missing, or twin-affected course ever gives `met`.
- All tests pass, and `ruff` and `mypy` are clean.

## Decisions made during generation

| # | Step | Decision | Why | Requirements impact |
|---|---|---|---|---|

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into the design documents before more code is written, followed by the requirements impact check (team standing rules).
- If the solver and the checker disagree, the approved rule decides which one is wrong. Neither the checker nor a test is loosened to make a schedule pass.
- **Condition from the team's approval (2026-12-13):** if the `protobuf` downgrade causes any test or vulnerability-scan failure in Step 1, work stops and it is reported before continuing.
- `data/` is not edited. A wrong prerequisite result that comes from the data is reported to the team.
