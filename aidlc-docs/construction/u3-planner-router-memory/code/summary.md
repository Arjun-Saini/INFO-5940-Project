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
uv run python -m tests.live.chat      # talk to it; courses and schedules are stand-ins
```

Database tests: `TEST_DATABASE_URL=postgresql://... uv run pytest`. Create tables: `uv run python -m app.db.migrate`.

## For teammates: filling a contract

Replace the body of the function. Nothing else needs to change, and `raise ToolFailure("no_match", ...)` and the other kinds in `app/models/agent.py` reach the model as errors it can act on.

| Owner | Function | Returns |
|---|---|---|
| Arjun (U2) | `tools/prereqs.py: evaluate` | `CheckPrereqsOutput` |
| Arjun (U2) | `tools/requirements.py: evaluate` | `CheckRequirementsOutput` |
| Arjun (U2) | `tools/planning.py: solve_with_checks` | `SolveResult` |
| Arjun (U1) | Write side of `courses`, `sections`, `topic_tags` (see `0001_foundation.sql`) | |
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
