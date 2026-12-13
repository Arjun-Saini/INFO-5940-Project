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
