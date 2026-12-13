# Code Generation Plan: U3, Connecting the Real Solver (Tier 1)

This plan covers the rest of U3. It includes the changes to U3's approved design, and each has its own approval in `audit.md`. Design changes C1 to C8 and then the code plan were approved by the team 2026-12-13. The U3 code review gate closes when this work is reviewed.

## Context

- **Stories**: US-02, US-03, US-04, US-07, US-09, and the demo script.
- **Depends on**: U1 (FA26 data) and U2 (solver and checker), both complete and in `main`.
- **Branch**: `u3/real-solver`, from `main`.
- **Excludes**: the UI (U5), materials and deadlines (U4), the summarizer and evaluation suites (Tier 2).

## Live run with the real solver, 2026-12-13

The 19 live tests pass with the real solver in place of the stand-in. Then whole conversations were run with the real models, the real solver and FA26 data in a real database, through the same functions the UI will call.

**What works:** the demo request, finding schedules, keeping one, pinning and excluding, swapping a section ("swap out my CS 4820 discussion"), asking which class "the 2:55" is, dropping and adding courses by code, and explaining a limit that can't be met.

**What does not.** Most of these requests were tried 3 times, with the same result each time.

| # | What happens | Why |
|---|---|---|
| F1 | All 3 demo schedules contain CS 6758, a PhD-level course | Pre-selection by level is not built yet (DEC-38) |
| F2 | The student has a schedule and says "no Friday classes" or "I also want CS 4414". Everything they asked for earlier is lost | The message is routed as a new plan, and a new plan replaces the old one |
| F3 | "Keep it under 13 credits" removes CS 4820, a course the student asked for. It should change only the credits (FR-REF-01) | The model adds `drop_courses` by itself. BR-08 does not check courses when refining |
| F4 | The description of the schedules can be false. It said one schedule "excludes CS 4744" when that schedule contains it | The model compares the schedules from a list of facts |
| F5 | "Can I take CS 4320?" starts a new plan. "Am I eligible for CS 4789?" was once answered "if you have taken CS 3780", without checking what the student took | Router example, and BR-18 looks up the course but not the student's result |
| F6 | "Replace CS 2850 with something else" looks for another section of CS 2850 | The prompt covers only section swaps |
| F7 | Tool calls are refused over format: "CS 4820-202 DIS" or "9:00 AM". Most are corrected on a retry. One request failed after 3 | Strict argument formats |
| F8 | Pinning a course before keeping a schedule starts again instead of keeping the other choices (US-03) | There is no working schedule yet |

## Changes to the approved U3 design

| # | Change | Fixes | Design rule |
|---|---|---|---|
| C1 | Topic courses start selected only if trusted **and** at levels 1000 to 4000 | F1 | DEC-38, already approved |
| C2 | If the student already has a plan, a new planning message **adds to it**. The panel shows the combined plan before anything is solved. New limits on the same thing replace old ones. Saying "start over" or "new schedule" clears it | F2 | New BR-19 |
| C3 | When refining, a course is added or dropped only if the message names it or asks to add, drop or replace something | F3 | BR-08 extended |
| C4 | Python writes the comparison of the schedules, as it already does for the plan and for failures. The model is no longer used there | F4 | "Explain" in section 4 changes. Also saves about 7 seconds for each result |
| C5 | Python also runs `check_prereqs` for a course named in a catalog question, and the model answers from that result. "Can I take ...?" is routed as a question | F5 | BR-18 extended |
| C6 | "Replace CS 2850 with something else" drops the course and fills the gap | F6 | Refine prompt |
| C7 | A section ID followed by its type, and times such as "9:00 AM", are accepted. Everything else is still refused | F7 | BR-02 unchanged |
| C8 | Before a schedule is kept, changes work from schedule A, as chat refinements already do | F8 | Section 4 |

C4 is the largest change. The alternative is to keep the model and accept that some comparisons will be wrong, because a prompt cannot guarantee a true one.

## Steps

- [x] **Step 1. Design documents.** Carry C1 to C8 into `business-rules.md` and `business-logic-model.md` before writing code
- [x] **Step 2. Planning.** `app/agents/planner.py`, `app/service.py`: C1, C2, C8. *US-02, US-03, DEC-38*
- [x] **Step 3. Refining.** `app/tools/grounding.py`, `app/tools/solve_tool.py`, refine prompt: C3, C6, C7. *US-07, FR-REF-01, MS-02*
- [x] **Step 4. Answers.** `planner.py`, `app/router.py`: C4, C5. Enrollment notes are included in the comparison. *US-03, US-04, DEC-34*
- [x] **Step 5. Trace.** Schedules that the checker rejected are added to the trace. *FR-ELG-08*
- [x] **Step 6. Offline tests.** One for each finding, using the exact model replies that caused it, plus a property test that adding to a plan never loses an earlier limit. *PBT-03*
- [x] **Step 7. Live tests on the real solver.** `tests/live/` uses the FA26 data and the real solver: the demo from step 1 to 6, and each finding above. `tests/live/chat.py` uses them too, so the team can try it in a terminal
- [x] **Step 8. Run everything.** `pytest`, database tests, live tests twice, `ruff`, `mypy`, `pip-audit`, `gitleaks`. Then the demo in the containers
- [x] **Step 9. Documentation.** U3 code summary, README section 2 if needed, and the exact schedules for steps 4 and 6 of the demo script. Then the requirements impact check

## Done when

- The demo's steps 1 to 6 run with real models, solver and data, and match the demo script.
- Each finding F1 to F8 has a test and no longer happens in 3 live tries.
- All tests pass, and `ruff` and `mypy` are clean.

Live results depend on the model. If a finding still happens after these changes, it is reported with its rate and not hidden.

## Requirements impact

None expected. C1 is DEC-38. C2, C3, C6 and C8 make the code meet FR-REF-01, FR-REF-02 and US-03. C5 makes it meet US-04. C4 changes how the text is written, not what FR-PLN-06 asks for. Filling in the demo script was agreed in Impact Question 4.

Checked again at approval against the wording of `requirements.md` and `stories.md`: still none. **Condition from the team:** if a change turns out to need a requirements or story update, work stops and the team is asked first.

## Decisions made during generation

| # | Step | Decision | Why | Requirements impact |
|---|---|---|---|---|
| G1 | 3 | When the model uses an unknown argument name, the error lists the valid names | The model guessed names and ran out of retries (F7). Nothing more is accepted than before | None. MS-02 and BR-02 are unchanged |
| G2 | 3, 4 | **New finding F9, new rule BR-24.** After a refinement, Python writes what changed, as C4 already does for the comparison | "Keep it under 13 credits" was answered "CS 3780 was dropped, CS 4321 was added" in 3 of 3 tries. CS 3780 was still there, and CS 4320 was the one replaced. The reply also left out that CS 4321 needs a corequisite check | None. FR-REF-01 to 03 and US-07 say what may change, not who writes the reply. FR-ELG-05 (show what to confirm) is now met here too |
| G3 | 4 | **New finding F10, C5 and BR-18 changed.** Python writes the answer to "Can I take CS 4320?" from the prerequisite result. C5 had the model answer from that result | The eligibility part was right, but with a no-Friday plan the model added a false claim in 6 of 6 tries, such as "CS 4414 does not have any sections that meet on Friday" (both discussions do). A prompt rule against it was tried first and changed nothing (6 of 6) | None. US-04 asks for the result, the catalog text and the reason, and now always gets them |

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into the design documents before more code is written, followed by the requirements impact check (team standing rules).
