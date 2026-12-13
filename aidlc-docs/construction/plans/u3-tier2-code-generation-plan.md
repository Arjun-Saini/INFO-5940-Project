# Code Generation Plan: U3 Planner, Router and Memory, Tier 2

**Design**: `u3-tier2-design-plan.md` (decisions 1 to 13), BR-25 to BR-29, business-logic-model.md sections 7 to 9
**Approval**: Saifei, 2026-12-13: "Approve and build", for the design and this plan together (audit.md)
**Branch**: none created here. Saifei commits after the code review

## Steps

- [x] **Step 1. Settings and models.** `WORKLOAD_PENALTY_WEIGHT` in `config.py` and `.env.example`; `PendingClarification.yes_no` and `ClarifyOption.request` (defaults keep saved sessions valid)
- [x] **Step 2. Running summary (BR-25 to 27).** New `app/memory.py`: `summarize_if_needed(state, trace)`, using the router model; `SessionState` keeps up to 40 turns and `conversation()` starts with the quoted summary; `service.handle_message` calls it after appending the turn
- [x] **Step 3. No other section fits (BR-28).** `planner._finish_refine` asks to replace the course; `router.resolve_pending` resumes a yes-or-no question on a short yes
- [x] **Step 4. "Nothing too heavy" (BR-29).** The panel text shows the credit target; the new setting is documented as waiting for the workload signal
- [x] **Step 5. Evaluation runner (decision 9).** `eval/run.py`, `eval/harness/core.py` (cases, results, report), `eval/harness/stores.py` (FA26 in memory, sessions in memory)
- [x] **Step 6. Routing suite (decision 11).** `eval/suites/routing.py`
- [x] **Step 7. Session-memory suite (decision 12).** `eval/suites/session_memory.py`
- [x] **Step 8. Cases (decision 13).** `eval/cases/dev/` and `eval/cases/final/` for both suites, on the FA26 catalog, all `"reviewed": false`
- [x] **Step 9. Tests.** `tests/planner/test_memory.py` (BR-25 to 27, with the two property tests), `tests/planner/test_tier2_refine.py` (BR-28, BR-29), `tests/eval/` (both suites with a scripted model, the report, and checks that every case file is valid: real intents, real FA26 course codes, separate dev and final cases); a live test of the summarizer
- [x] **Step 10. Verify.** All tests with Postgres, `ruff`, `mypy` on `app` and `eval`, deliberate bugs in the new rules
- [x] **Step 11. Documents.** U3 code summary, `unit-of-work.md` (the runner's first version is U3's), state and audit

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into the design documents before more code is written, followed by the requirements impact check (team standing rules).

## Results

All 11 steps done on 2026-12-13. 590 offline and database tests pass (61 new). 20 of 20 planted bugs caught after 5 tests were added. `ruff` and `mypy` clean. Live tests and the evaluation run need Ollama. See `u3-planner-router-memory/code/summary.md`.

## Decisions made during generation

| # | Decision | Why | Requirements impact |
|---|---|---|---|
| G1 | The 40-turn limit moved from `SessionState.append_turn` to `app/memory.py`, and one foundation test changed to match | A test found that `append_turn` dropped the oldest turn silently at 40, so the summarizer never saw it and never added its note (BR-27) | None |
| G2 | A yes-or-no question accepts only yes or no words, never numbers or "the second one" | A deliberate-bug check showed "2" would pick "keep the course" and then run the replacement anyway | None |
| G3 | `eval/run.py` stops with one sentence when Ollama is down, instead of a traceback | Running it without Ollama | None |
