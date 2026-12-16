# U3 Code Summary

## Where things are

| README technique | Code |
|---|---|
| 1 Multi-agent design | `app/agents/loop.py` (shared loop), `planner.py`, `materials.py`, `app/service.py` (dispatch and handoff) |
| 2 Intent identification | `app/router.py` |
| 3 Tool calling | `app/tools/`, with the limits in `app/agents/loop.py` |

Supporting code: `config.py`, `llm.py`, `errors.py`, `tracing.py`, `state.py`, `models/`, `db/`.

## Run it

```bash
uv sync
uv run pytest                         # offline tests
uv run ruff check . && uv run mypy app

ollama pull qwen3:8b && ollama pull llama3.2:3b
uv run pytest -m live                 # real models
uv run python -m tests.live.chat      # talk to it, with the FA26 courses and the real solver
```

Database tests: `TEST_DATABASE_URL=postgresql://... uv run pytest`. Create tables: `uv run python -m app.db.migrate`.

## For teammates: filling a contract

The course data, prerequisite check and solver are done (U1, U2). For the rest, replace the body of the function. Nothing else needs to change, and `raise ToolFailure("no_match", ...)` and the other kinds in `app/models/agent.py` reach the model as errors it can act on.

| Owner | Function | Returns |
|---|---|---|
| Arjun (U2) | `tools/requirements.py: evaluate`. Deferred (DEC-28) | `CheckRequirementsOutput` |
| Sai (U4) | `tools/materials.py: retrieve` | `SearchMaterialsOutput` |
| Sai (U4) | `tools/deadlines.py: extract` | `ExtractDeadlinesOutput` |
| Sai (U4) | `tools/export.py: build` | `IcsFile` or `NothingToExport` |
| Sai (U4) | `tools/citations.py: validate` | `CitationCheck` |
| Sai (U4) | `tools/ownership.py: require_document`. Until then every document is refused | the document |
| Sai (U4) | `agents/materials.py: rewrite_query` | `RewrittenQuery` |
| Elise (U5) | UI calls only `app/service.py`. Catch `UserFacingError` from button actions | |

U4 filled its contracts on 2026-12-15, except `rewrite_query`, which is Tier 2 (see the U4 code summary).

When a contract is filled, update its line in `tests/planner/test_tools.py::test_unbuilt_tools_say_so`.

## Live testing

First run, 2026-12-10, on macOS with Ollama 0.40.21, `qwen3:8b` and `llama3.2:3b`: 16 of 18 passed, including all 13 routing examples. Reading the raw replies (`uv run python -m tests.live.diagnose`) found three defects, now fixed, with the replies kept as tests in `tests/planner/test_real_model_replies.py`:

| Symptom | Cause | Fix |
|---|---|---|
| Prerequisite questions got "couldn't find that" | The model called `check_prereqs`, which is not built, and gave up | BR-18 |
| "Swap out the 8am" changed nothing | Limits were shown as JSON, so the model copied them into the call. Its "let me try again" was taken as an answer | Limits are shown in words, and BR-17 |
| Limits nobody asked for, such as "nothing after 11:59 PM" | The check on what the student said was too loose | BR-08, `app/tools/grounding.py` |

Thinking on took 47 s for one step against 6 s off, which supports leaving it off (NFR-PERF-04).

Second run, 2026-12-13, on macOS with Ollama 0.40.22 and the same models: **19 of 19 passed** in 63 s. With Postgres 16 (pgvector 0.8.1), all 266 offline and database tests passed. The 0.6 threshold and the 90% routing target are unmeasured.

## Real solver, 2026-12-13

U3 now runs on the FA26 data (U1) and the real solver and checker (U2). Whole conversations, instead of single messages, found 10 problems. Each has offline tests in `tests/planner/test_real_solver_findings.py`, and those that depend on a model also have live tests in `tests/live/test_real_solver.py`.

| # | Problem | What was changed |
|---|---|---|
| F1 | Graduate courses were pre-selected | Only trusted tags at levels 1000 to 4000 start selected (BR-20) |
| F2 | "I also want CS 4414" lost the earlier plan | A new message adds to the plan, and "start over" clears it (BR-19) |
| F3 | "Keep it under 13 credits" dropped a course the student asked for | A course changes only if the message asks for it (BR-08) |
| F4 | The comparison of schedules was sometimes false | Python writes it (BR-21) |
| F5 | "Can I take CS 4320?" started a new plan, or was answered without the student's record | Routed as a question, with the prerequisite result (BR-18) |
| F6 | "Replace CS 2850 with something else" only tried another section | The course is dropped and the gap is filled |
| F7 | Calls were refused over format, such as "9:00 AM" | Those formats are accepted. Unknown arguments are answered with the valid names |
| F8 | Pinning before keeping a schedule started again | Changes start from schedule A (BR-22) |
| F9 | After a refinement, the reply named the wrong course as dropped, 3 of 3 tries | Python writes what changed (BR-24) |
| F10 | "Can I take CS 4414?" added a false claim that the course never meets on Friday, 6 of 6 tries | Python writes eligibility answers (BR-18) |

F9 and F10 were found during coding and go beyond the approved changes C4 and C5 (decisions G2 and G3 in the plan).

**Where the model still writes the answer:** other catalog questions ("What is CS 4820 about?") and, once U4 is done, answers from course materials. Those can still be wrong. The 6 such answers read after the last fix were correct.

**Known limits**

- If a message names one course by code and another loosely ("replace CS 2850 with the NLP class"), only the one with a code is changed.
- Finding the plan took 7 seconds and refining 5 in the container run, on one Mac.

**Checks on the final code:** 529 offline and database tests pass. All 29 live tests pass in 3 of 3 runs. `ruff`, `mypy`, `pip-audit` and `gitleaks` are clean. Steps 1 to 6 of the demo script ran in the containers through `app/service.py`, with the schedules now written in `stories.md`. The UI does not exist yet (U5), so no buttons were clicked.

## Tier 2, 2026-12-13

Design and plan: `plans/u3-tier2-design-plan.md` and `plans/u3-tier2-code-generation-plan.md`, approved together by Saifei. Started before U4, U5 and Build and Test at Saifei's request (audit.md).

| Item | Rule | Code |
|---|---|---|
| Running summary: past 20 turns, the router model folds the older ones into a summary of at most 1,200 characters and keeps 6. Agents get it quoted as data; the router does not. A failed summary never fails a request and is retried; past 40 turns the oldest are dropped with a note. Never traced | FR-MEM-02, BR-25 to 27 | `app/memory.py`, `app/state.py`, `service.handle_message` |
| When a section swap fails because no other section fits, the reply offers to replace the course, and a short yes does it | US-07, BR-28 | `planner._offer_replacement`, `router.resolve_pending`, `PendingClarification.yes_no`, `ClarifyOption.request` |
| "Nothing too heavy" also shows its lower credit target. `WORKLOAD_PENALTY_WEIGHT` (default 20) is the configurable weight | US-05, FR-PLN-04, BR-29 | `planner._limits`, `config.py`, `.env.example` |
| Evaluation runner, first version: `uv run python -m eval.run [--suite NAME] [--final] [--limit N]`, reports in `eval/reports/` | FR-EVAL-01 to 03, 05 | `eval/run.py`, `eval/harness/` |
| Routing suite: 10 development and 50 final messages. Intent accuracy (target 90%), confusion matrix, scope, clarifying questions, and whether the 0.6 threshold helps | Requirements section 7, FR-RTE-03 | `eval/suites/routing.py`, `eval/cases/*/routing/` |
| Session-memory suite: 2 development and 5 final conversations, state checked after every step, including the handoff and a 25-step conversation that exercises the summary | Requirements section 7 | `eval/suites/session_memory.py`, `eval/cases/*/session_memory/` |

**Waiting for others.** Ranking by workload (US-05) needs the workload signal (U1 Tier 2) and a solver penalty (U2), both Arjun's. The judge model and coverage report are U5's additions to the runner.

**The cases need the team's review.** Every case file has `"reviewed": false`, and reports count unreviewed cases.

### Tests

| File | Checks |
|---|---|
| `tests/planner/test_memory.py` | When the summary is written and what it receives; quoting and escaping; never traced; four kinds of failure; the 40-turn limit; a property test that no turn is lost (500 random examples pass) |
| `tests/planner/test_tier2_refine.py` | On the real FA26 data: swapping CS 3780's only lecture offers to replace the course, and "yes please" does it without asking the router; what counts as yes; the credit target in the panel; the new setting |
| `tests/eval/test_case_files.py` | Every case is valid, uses real intents and FA26 courses, and the final sets have 50 messages and 5 conversations, separate from the development ones |
| `tests/eval/test_suites.py` | Both suites with a scripted model. Every drafted conversation (53 final steps, 140 expectations) holds with an ideal model, so the expectations are consistent with the real router, planner, solver and checker. The report, the command, and the message when Ollama is down |
| `tests/live/test_live_memory.py` | The summary from the real router model |
| `tests/foundation/test_foundation.py` | One existing test changed: the 40-turn limit is now applied by `app/memory.py` (BR-27), not by `SessionState` |

### Results (2026-12-13, Linux workspace)

| Check | Result |
|---|---|
| Offline and database tests | 590 pass (529 before, 61 new) |
| Breaking the new code on purpose, 20 ways | 15 caught at first; tests were added for the other 5, and all 20 are now caught |
| `ruff`, `mypy` on `app` and `eval` | Clean |
| Live tests and the evaluation run | **Not run yet: they need Ollama.** `uv run pytest -m live` (30 tests) and `uv run python -m eval.run` |

## Course edits in the kept schedule (2026-12-16)

Plan: `construction/plans/course-edits-code-generation-plan.md` (design: `course-edits-design-plan.md`, DEC-50 to DEC-52, FR-SEL-04, US-26, BR-30 to BR-35). Decisions G1 to G7 are in the plan.

| Part | Code | Stories |
|---|---|---|
| Models: `Schedule.edited`, `added`, `warnings`, `no_longer_met`, `checked`; `ScheduleEdit`; `SectionGroup` | `app/models/planning.py` | US-26 |
| Edit logic: section choices, add, remove, sorting the checker's findings | `app/tools/schedule_edits.py` (uses `checker.check` unchanged) | US-26 |
| Service: `add_course`, `remove_course`, `course_groups` | `app/service.py` | US-26 |
| Page: the "Yours · edited" tab, "Add a course", Remove, "Change sections", warnings, the second click before keeping another schedule | `app/ui/schedules.py`, `app/ui/session.py`, `app/ui/sidebar.py` (a pointer in the Syllabi menu) | US-26, US-09 |
| Tests | `tests/planner/test_schedule_edits.py`, `tests/planner/test_schedule_edits_props.py`, `tests/ui/test_course_edits_page.py`, `tests/strategies.py` | |

**For Arjun (DATA):** `schedule_edits` calls `checker.check` with a `SolveProblem` built as `planning._problem` builds it, with nothing to keep or swap. Please check that the sorting by rule (BR-30) and G3 use the checker correctly.

**Verification:** see the plan. Not checked: the real catalog in Postgres, and the real models.
