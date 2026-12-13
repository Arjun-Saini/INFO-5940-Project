# Design Plan: U2 Eligibility and Solver, Tier 1

**Stages covered by this gate**: Functional Design. NFR Design is skipped for this unit, as the execution plan says
**Stories**: US-03, US-04
**Requirements**: FR-ELG-01, 03, 04, 05, 06, 07, 08, 10; FR-ING-08; NFR-COR-01, 02; NFR-PERF-03; NFR-TEST-05(a), (b), (c)

## Plan

- [x] Check both open points from the U1 review against the real FA26 data
- [x] Prototype the solver on the real data, outside the repository
- [x] Functional Design: `functional-design/`
- [x] Check Security Baseline and PBT rules
- [x] Check the impact on requirements and user stories: Questions 11 to 13 in `requirements-impact-questions.md`
- [x] Team answers to Questions 11 to 13: all A (2026-12-13)
- [x] Team approval (2026-12-13)
- [x] Carry the shared model changes into `component-methods.md`, and the answers into the affected documents

## The two open points

| Point | FA26 courses affected | Design |
|---|---|---|
| A course with no listed prerequisites whose cross-listed twin has some | CS 5700 (twin CS 3700), CS 5789 (CS 4789), CS 5820 (CS 4820) | `needs_confirmation` with the twin's text, never `met` (rule ELG-04, Question 11) |
| Topic sets pre-select graduate courses | 8 of the 12 pre-selected `ml` courses are level 5000 or higher | Listed, not pre-selected (rule TOP-01, Question 12). The change is in `app/agents/planner.py`, which is Saifei's, so it is made with the rest of U3 and needs Saifei's approval |

## What the prototype showed (2026-12-13)

| Measure | Result |
|---|---|
| Time for one solve, 76 courses | Under 10 ms. The limit is 5 s |
| "2 ML electives, no Friday classes, and CS 3700", for the demo student | 3 schedules, each with CS 3700, CS 3780 and CS 4787 plus one course added by the solver: CS 2024, CS 1710 or CS 4210 |
| The same with today's pre-selection | All 3 schedules contain CS 6758, a PhD-level course |
| The same with CS 4820 instead of CS 3700 | No schedule, because the lecture meets on Fridays |

These come from a prototype. The real solver's results are checked again at the code review.

## Question categories considered

| Category | Result |
|---|---|
| Business logic, rules, domain model | Fixed by FR-ELG and DEC-14, 21 to 23, 27, 30, 33 to 35. Remaining choices are below |
| Data flow, integration | `solve_with_checks` and `evaluate` already exist as contracts. U3 code does not change in this unit |
| Error handling | Infeasible, timeout and failed-check results are separate (FR-ELG-10) |
| Performance | Measured in the prototype |
| Frontend | N/A: no UI in this unit |

## Decisions to review

| # | Decision | Why |
|---|---|---|
| 1 | "2 ML electives" means exactly 2 from the selected set. A course the student named may be one of them. A course in two topic sets counts for only one | Extra courses then always come from the fill pool and are labeled solver-chosen. "2 ML and 1 AI" means 3 courses |
| 2 | The solver adds a course only if the schedule would fall short without it: below the minimum credits, or below the credit target if there is one | FR-ELG-03 says to fill only what is needed |
| 3 | Fewer `needs_confirmation` courses always ranks first. Preferences come next, then fewer added courses, then higher-level added courses | Follows US-03. The last step is a new tie-break: without it, intro courses fill a junior's schedule |
| 4 | When the student refines or pins, keeping their current courses and sections comes before everything in decision 3 | FR-REF-01, US-03 |
| 5 | A course with variable credits counts as its minimum | Only project and independent study courses vary. A single number is needed for the total |
| 6 | Sections of a course that meet at the same times count as one choice | Otherwise schedules B and C could differ only by two identical discussion sections |
| 7 | When nothing fits, the solver names a cause only if one fact alone proves it, such as "every CS 4820 section breaks a limit on days or times" | Without it, the demo's most natural request fails with no explanation. Full conflict analysis stays Tier 2 (FR-ELG-09) |
| 8 | `SolveResult` lists the schedules the checker rejected, and they are logged | FR-ELG-08 says failures must be traced, and `solve_with_checks` has no trace. U3 copies the list into the trace when it connects the solver |
