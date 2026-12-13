# U2 Domain Entities

## Shared models, in `app/models/planning.py`

| Model | Change | Why |
|---|---|---|
| `PrereqStatus`, `CheckPrereqsOutput` | Moved here from `app/tools/prereqs.py`, which still exports them | The checker may import only `app.models` (R4) |
| `SolveProblem` | New: the interpretation, the term's courses and their prerequisite results, completed courses, and for changes the IDs of the current sections and those to swap | The one input of both the solver and the checker |
| `CheckReport` | New: `violations`, and `ok` when it is empty | The checker's answer |
| `EnrollmentNote` | New: `course_id`, `text` | DEC-34 |
| `Schedule.enrollment_notes` | New, default empty | FR-ELG-05. U5 shows it |
| `SolveResult.rejected` | New, default empty: what the checker found in dropped schedules | FR-ELG-08. U3 adds it to the trace |

The new fields have defaults, so saved sessions and U3 code keep working.

## Modules

| Module | Job | May import |
|---|---|---|
| `app/tools/prereqs.py` | Prerequisite results for one course or many | `app.models`, `app.db` |
| `app/tools/solver.py` | The CP-SAT model | `ortools`, `app.models` |
| `app/tools/checker.py` | The separate check | `app.models` and the standard library |
| `app/tools/planning.py` | `solve_with_checks`, causes, labels | All of the above |

A new import test allows `ortools` only in `app/tools/solver.py`.

## Settings

`SOLVER_TIME_LIMIT_S` exists (5 seconds). The cost weights are constants in `solver.py`, because their order is a rule, not a setting.

## Testable properties (PBT)

| Property | Rule |
|---|---|
| Every schedule from `solve_with_checks` meets SCH-01 to SCH-12, judged by a simple second implementation in the tests | NFR-TEST-05(a), PBT-03 |
| Every solver result passes the checker. Each kind of planted violation fails it | NFR-TEST-05(b), PBT-03 |
| On small catalogs, the solver says `infeasible` only if trying every combination finds nothing | PBT-03 |
| Adding completed courses never turns `met` into something else. None without twin text is `met`. Uncertain and missing are always `needs_confirmation`. ELG-04 and ELG-05 never give `met` | NFR-TEST-05(c), PBT-03 |
| Adding a preference never changes whether a schedule exists | PBT-03 |
| The same request gives the same answer | PBT-03 |
| New models to JSON and back are unchanged | PBT-02 |

Generators (PBT-07): small random catalogs with groups, sections, dates, twins and overlaps, and random requests on them. PBT-08 and 09: compliant, configured in U0.
