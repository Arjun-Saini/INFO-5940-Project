# U2 Code Summary: Eligibility and Solver, Tier 1

A planning request now gives up to three real FA26 schedules. The solver builds them, and a separate checker approves each one before the student sees it.

## What was built

| Where | What |
|---|---|
| `app/tools/prereqs.py` | `met`, `unmet` or `needs_confirmation`, with the reasons. One course (`evaluate`) or all (`evaluate_all`) |
| `app/tools/checker.py` | Rules SCH-01 to SCH-12, written from the design and sharing no code with the solver |
| `app/tools/solver.py` | The CP-SAT model, the cost order, up to three schedules, and the tie-break |
| `app/tools/planning.py` | `solve_with_checks`: proven causes, solving, checking, conditions, enrollment notes |
| `app/models/planning.py` | `SolveProblem`, `CheckReport`, `EnrollmentNote`, `Schedule.enrollment_notes`, `SolveResult.rejected` |
| `tests/eligibility/` | Unit and property tests, and a second version of the rules that tries every combination |

New package: `ortools` 9.15.6755. `protobuf` goes from 7.37.0 to 6.33.6.

## Decided at the code review (2026-12-13)

1. **Connecting the real solver** (Saifei). The functions U3 calls now work, so merging into `main` connects it. **Approved.**
2. **Two U3 tests failed.** `test_agents.py::test_without_a_solver_the_student_is_told_plainly` and `test_service.py::test_without_a_solver_the_button_says_so` expect "isn't available yet", which was no longer true. The plan missed them, and the plan's approval did not cover them. **Change approved:** the solver now reports "unavailable" inside each test, so they still check that the student is told plainly.

## Results on FA26 data

The demo request (CS 3700, 2 ML courses, no Friday), with topic courses selected as DEC-38 says:

| Schedule | Courses | Credits | Added by the solver |
|---|---|---|---|
| A | CS 3700, CS 3780, CS 4787, CS 2024 | 13 | CS 2024 |
| B | CS 3700, CS 3780, CS 4787, CS 1710 | 14 | CS 1710 |
| C | CS 3700, CS 3780, CS 4744, CS 4210 | 15 | CS 4210 |

- Days, times, dates and credits were compared with the original Class Roster response. All match.
- Each request took 15 to 43 ms, including the database reads. The limit is 5 seconds.
- The prerequisite results of all 76 courses were compared with the catalog text for the demo student. All 17 trusted rules gave the right answer (9 `met`, 8 `unmet`). All 28 uncertain courses gave `needs_confirmation`. Of the 31 courses with no prerequisites, 28 gave `met`, and CS 5700, CS 5789 and CS 5820 gave `needs_confirmation` because of their twins.
- The Mac and the Linux container gave identical schedules. The image is 2.45 GB, up from 2.33 GB.

## Bugs found by testing, and fixed

| Bug | Found by |
|---|---|
| After finding one schedule, the solver skipped every larger one containing the same sections, so students could see fewer choices | Comparing with every combination |
| Among equally good schedules, the choice depended on the machine | Running in the container |
| The rule shown for an uncertain course could be wrong but read like fact. It now starts with "unverified: " | Reading the 76 results |

## Checks

| Check | Result |
|---|---|
| Offline and database tests | 495 pass |
| Live tests | 19 of 19 pass. They use a stand-in solver |
| Deep random search on the final code | 8,000 new random cases for each of the 5 properties, no failures |
| Breaking the code on purpose, 30 ways | 29 caught at first. A test was added for the other, and it is now caught |
| `ruff`, `mypy`, `pip-audit`, `gitleaks` | Clean |

## Decisions during generation

G1 to G8 in the code generation plan. None changes a requirement.

## Known limits

- **The catalog does not list every overlap.** CS 2112 covers the same topics as CS 2110, but the Class Roster does not mark them as overlapping. A student who completed CS 2110 can be offered CS 2112. The student can exclude it.
- **Uncertain prerequisites stay possible.** A first-year student with no completed courses can be offered CS 4787 as `needs_confirmation`, because its catalog text is ambiguous. Schedules with fewer such courses rank first, but the cost order also prefers higher-level added courses.
- **The demo's schedule A has nothing to swap.** Each of its courses has only one lecture that fits.

## For the rest of U3

- Pre-select topic courses by level (DEC-38). Until then, the panel still pre-selects courses such as CS 6758.
- Copy `SolveResult.rejected` into the trace (FR-ELG-08).
- Pinning or excluding a course before any schedule is kept re-solves from the beginning, because there is no working schedule yet. US-03 asks to keep every other choice where feasible. U3 should decide which schedule to keep.
- Fill in step 4 of the demo script from the table above, and rerun the live tests with the real solver.
