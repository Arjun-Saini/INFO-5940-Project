# U5 Tier 2: Plan and Questions

**Unit**: U5 UI and Evaluation, Tier 2. **Owner**: Elise (UX). **Started**: 2026-12-15. **Deadline**: 2026-12-16
**Status**: waiting for the answers below. The steps are written after that, then approved (gate 2). No code before that approval.

The design stage for this pass is "minimal (evaluation harness)". The harness exists already, so this plan also holds the design decisions and there is no separate design document.

## What Tier 2 contains, and what exists

| Part | Requirement | State |
|---|---|---|
| Trace viewer, with `list_traces` and `get_trace` | US-21, FR-UI-01 | **Not built.** Traces are already stored for every request |
| Progress indicators | FR-UI-02 | Done in Tier 1: every slow action shows that it is working |
| Term and checked requirement categories | FR-UI-04 | Term: done in Tier 1. Categories: deferred by the team (DEC-28) |
| Evaluation runner and report | US-22, FR-EVAL-01 to 03 | Exists (built with U3), with 2 of the 8 suites |
| Evaluation suites | US-22, requirements section 7 | See the next table |
| Scores from a second model | FR-EVAL-04 | **Not built** |

| Suite | Owner | Cases required | State |
|---|---|---|---|
| Routing | Saifei | 50 messages | Built. Cases not yet reviewed by the team |
| Session memory | Saifei | 5 conversations | Built. Cases not yet reviewed by the team |
| Planning | Arjun and Saifei | 15 requests | Missing |
| Prerequisite parsing | Arjun | 30 courses | Missing |
| Topic tagging | Arjun | 40 courses | Missing |
| Retrieval and cited answers | Sai | 30 questions | Missing |
| Deadline extraction | Sai | 3 syllabi | Missing. The project has 1 sample syllabus |
| Query rewriting on and off | Sai | The same 30 questions | Cannot be built yet: query rewriting itself (US-13) is not built |

The README promises these results, so the evaluation matters more for the final report than the trace viewer.

> **Note, 2026-12-16 (Saifei).** The trace viewer was built on 2026-12-15 as a direct edit and is recorded in `construction/plans/direct-edits-2026-12-15-change-plan.md` as DEC-46. It answers Question 1 in part (the trace viewer is built; the suites are not) and Question 4 with option B: the page appears only when `DEVELOPER_MODE=true` in `.env`. Elise, please confirm or ask for changes. The six suites not built are deferred (DEC-48), and Question 3 is answered by that deferral of FR-EVAL-04 unless you reopen it.

## Questions

## Question 1
What should this pass contain?

A) Trace viewer, and the five missing suites that can be built now. Query rewriting is reported as "not built" (recommended. The suites belong to other owners, so tell them first, to avoid double work)

B) Only the trace viewer. The other owners build their suites

C) Only the suites, because the final report needs them. The trace viewer is deferred

X) Other (please describe after [Answer]: tag below)

[Answer]:

## Question 2
Who writes the correct answers that the app is compared with?

A) Claude drafts them from the catalog and syllabus text, without looking at the app's own results. They are marked "not reviewed" in the report until a teammate has checked them (recommended)

B) Each owner writes their own by hand, and Claude builds only the code that runs them

X) Other (please describe after [Answer]: tag below)

[Answer]:

## Question 3
The requirements ask that a different model scores open answers from 1 to 5. Which one?

A) `llama3.2:3b`, which is already installed. It is a small model, so its scores are weak evidence. The report says so, and marks about 20% for checking by hand (recommended)

B) No model scores. Report only measures that code can check, such as correct citations. This changes FR-EVAL-04, so the team must agree

X) Other (please describe after [Answer]: tag below)

[Answer]:

## Question 4
Where does the trace viewer appear? It is for developers. It shows requests from every session on this computer, with search words but no document text.

A) As a third page, "Traces", always in the top bar. Simple, and easy to show in the demo (recommended)

B) Only when a setting in `.env` turns it on, so that students never see it

X) Other (please describe after [Answer]: tag below)

[Answer]:

## Question 5
How is the work delivered?

A) On a new branch, `u5/tier2`, with its own pull request. Pull request 2 stays as it is and can be merged first (recommended)

B) On `u5/ui`, added to pull request 2

X) Other (please describe after [Answer]: tag below)

[Answer]:
