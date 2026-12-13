# Design Plan: U3 Planner, Router and Memory, Tier 2

**Stages covered**: Functional Design (update) and NFR Design (light), as the execution plan runs them for U3
**Requested by**: Saifei (PLAN owner), 2026-12-13: "ok, finish tier 2"
**Order of work**: the team had put U3's Tier 2 on hold until every unit's Tier 1 and Build and Test are done (completion plan, Question 1). Saifei, as the unit owner, asked to start it now. It runs alongside U4 and U5, and touches neither, except the minimal evaluation runner (decision 9). This is recorded in `audit.md` for the team
**Gates**: the design and the code plan are approved together, then the code review (Saifei's choice, as for the rest of Tier 1)
**Stories**: US-05 (U3's part), US-07, US-22 (U3's suites); FR-MEM-02, FR-RTE-03 to 05, FR-EVAL-01 to 03 and 05 for the routing and session-memory suites

## Plan

- [x] Read the unit's Tier 2 scope (`unit-of-work.md`), FR-MEM-02, FR-RTE-03 to 05, FR-EVAL-01 to 05, requirements section 7, US-05, US-07 and the code on `main` (f399db5)
- [x] Check what is already built (table below)
- [x] Questions to Saifei, answered (below)
- [x] Functional Design update: `u3-planner-router-memory/functional-design/`
- [x] NFR Design (light): `u3-planner-router-memory/nfr-design/nfr-design-patterns.md`
- [x] Check Security Baseline and PBT rules
- [x] Requirements impact check: none (below)
- [x] Approval of this design together with `u3-tier2-code-generation-plan.md` (Saifei, 2026-12-13)

## What Tier 2 still needs

| Tier 2 item (unit-of-work.md) | State on `main` |
|---|---|
| `REFINE_SPEC`, `refine`, `apply_changes` (US-07) | Built. One criterion is missing: when no other section fits, offer to replace the course |
| "Nothing too heavy" (US-05) | Read into a lower credit target and a lighter-workload preference. Ranking by workload needs the workload signal (U1 Tier 2, FR-ING-05) and a solver penalty (U2, FR-ELG-06) |
| Topic switches, `out_of_scope`, clarifying questions (FR-RTE-03 to 05) | Built and tested in the Tier 1 pass |
| Running summary (FR-MEM-02) | Not built. `SessionState.summary` exists and stays empty; turns past 20 are dropped |
| Routing (50 messages) and session-memory (5 conversations) evaluation suites | Not built. There is no `eval/` folder, and the shared runner (EV-1) is U5 Tier 2 |

## Questions (answered 2026-12-13 in the question dialog)

| # | Question | Answer |
|---|---|---|
| 1 | The suites need `uv run python -m eval.run`, which the unit plan gives to U5 | **Suites plus a small runner.** U3 builds a minimal `eval/run.py` and report format that U5 extends |
| 2 | US-05's ranking needs Arjun's workload signal and a solver change | **U3's part only, the rest flagged.** Finish the planner side, with a configurable penalty weight, and record that the ranking waits for U1 and U2 Tier 2 |
| 3 | Who writes the evaluation cases | **Claude drafts, the team reviews.** All cases are marked unreviewed until checked |
| 4 | Gates | **Like last time.** Design and code plan approved together, then the code review |

## Decisions to review

| # | Decision | Why |
|---|---|---|
| 1 | **When to summarize.** After a turn is added, if the session holds more than 20 turns, the oldest ones are folded into the summary in one call, keeping the 6 most recent. So the summarizer runs about once every 15 turns, not on every message | FR-MEM-02 ("about 20 turns"). One call per 15 turns keeps latency low (NFR-PERF-01) |
| 2 | **What the summary holds.** What was asked, answered and decided, in at most 1,200 characters. Not the structured state (completed courses, limits, schedules, kept schedule), which already lives in `SessionState` and is passed separately | FR-MEM-02: "the summary, relevant state and up to 6 recent turns". Keeping state out of the summary means it can never contradict the state |
| 3 | **Who receives it.** The agents that already get recent turns (catalog answers and the materials agent) get the summary first, quoted as data, then up to 6 turns. The router keeps its 3 recent turns and does not get the summary | FR-MEM-02 says specialists. The router needs only the latest exchange to resolve "it" |
| 4 | **The summary is untrusted.** It is written by a model from the student's messages and syllabus answers, so it is passed inside the same escaped data markers as catalog text, and the summarizer is told to ignore instructions in the turns | MS-01, BR-14 |
| 5 | **If the summarizer fails** (Ollama down, an empty or too-long reply), the request still succeeds. The turns are kept and the summary is tried again on the next turn. Past 40 turns, the oldest are dropped and the summary says some earlier messages were not summarized | A summary is never worth failing a student's request. The 40-turn cap bounds the session document (existing limit in the NFR design) |
| 6 | **Tracing.** The summarizer gets its own span with the number of turns folded and the tokens used, never the summary text | BR-15, FR-TRC-03 |
| 7 | **US-07, last criterion.** When a swap fails because no other section of the course fits, the reply says so and asks "Should I replace CS 3410 with a different course instead?". A short "yes" then runs that replacement (through the existing clarifying-question mechanism); anything else is routed as usual | US-07. Resuming on "yes" avoids the router seeing a bare "yes" with no request in it |
| 8 | **US-05, U3's part.** The panel's nice-to-have list also shows the lower credit target ("aim for 12 credits"). A new setting, `WORKLOAD_PENALTY_WEIGHT` (default 20), is the configurable weight FR-PLN-04 asks for; the solver uses it once the workload signal exists. The workload ranking is recorded as waiting for U1 and U2 Tier 2 | Saifei's answer 2. The interpretation already treats it as a preference only (test exists) |
| 9 | **Minimal evaluation runner.** `uv run python -m eval.run [--suite NAME] [--final] [--limit N]` runs U3's two suites and writes a report to `eval/reports/` (Markdown and JSON) with raw counts next to percentages, models, `num_ctx`, `TODAY_OVERRIDE`, the router threshold, latency, tokens, and cost 0. Other units add a suite by adding a module. U5 extends it with the judge model and the coverage report | Saifei's answer 1. FR-EVAL-01 to 03 and 05 |
| 10 | **What the suites run on.** The real models, router, planner, solver and checker, with the FA26 catalog loaded in memory exactly as Arjun's live tests do (`catalog.install(real=True)`) and in-memory session storage. No Postgres is needed | Same as the live tests, so any teammate can run it. Postgres itself is covered by the database tests |
| 11 | **Routing suite.** Each case is a message, the session around it (nothing yet, proposed schedules, or a kept schedule, plus any recent turns) and the expected intent, scope and whether a clarifying question is expected. It calls only the router. Reported: intent accuracy (target 90%), a confusion matrix, scope accuracy, clarifying questions asked when expected and when not, and how many low-confidence messages had the right intent anyway, to decide whether the 0.6 threshold helps (FR-RTE-03) | Requirements section 7 |
| 12 | **Session-memory suite.** Each case is a scripted conversation of chat messages and button presses (completed courses, find schedules, keep, pin, exclude). After every step, chosen parts of the state are compared with what is expected: intent, limits, inclusions, credit range, proposed and kept schedules, and the summary. One of the five runs past 20 turns, to exercise the summarizer. Reported: steps whose state matched, out of all steps, and every mismatch | Requirements section 7: "expected and actual state match after every turn, including the handoff from planning to materials" |
| 13 | **Cases.** Development examples (10 routing messages, 2 conversations) and frozen final cases (50 messages, 5 conversations), in separate folders, on the real FA26 catalog. Every file has `"reviewed": false` until the team checks it, and the report counts unreviewed cases. They are never read by the app | Saifei's answer 3. FR-EVAL-05 |

## Not in this design

- The workload signal and its ranking (U1 and U2 Tier 2, Arjun).
- The judge model, the coverage report and the other units' suites (U5 and the feature owners).
- Running the suites with the real models: that needs Ollama on a laptop. The suites are tested offline with a scripted model.

## Requirements impact

None. FR-MEM-02, US-07 and FR-EVAL-01 to 03 and 05 are met as written. US-05 already says it depends on US-19 (the workload signal). Decision 9 changes who builds the first version of the runner, which is in `unit-of-work.md` (application design), not in `requirements.md` or `stories.md`.

## Security Baseline and PBT

- SECURITY-03: the summary and the evaluation reports hold no document text in traces; the summary is never traced. SECURITY-05: the summary has a length limit, and the case files are validated with Pydantic. MS-01 / BR-14: the summary is passed as quoted data. 01, 04, 09, 10, 11, 13 and 15 unchanged; 02, 06, 07, 08, 12 and 14 N/A.
- PBT-02: `SessionState` with a summary still round-trips. PBT-03: two new invariants (domain-entities.md). PBT-07, 08 and 09 unchanged.
