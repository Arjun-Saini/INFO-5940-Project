# Course Edits in the Kept Schedule: Code Generation Plan

**Raised by**: Saifei (PLAN). **Written**: 2026-12-16. **Deadline**: 2026-12-16
**Design**: `construction/plans/course-edits-design-plan.md` (approved 2026-12-16) and `course-edits-clarification-questions.md` (Q1:A). DEC-50 to DEC-52, FR-SEL-04, US-26, BR-30 to BR-35 (U3 business rules), flow F5a (`services.md`)
**Status**: approved by Saifei 2026-12-16 ("Approve & Continue", Question 1:A). Code generated 2026-12-16. Waiting for code review (gate).
**Branch**: the same uncommitted working copy as the direct edits, for `docs/direct-edits`. Alternatively, a separate branch `u3/course-edits` after that one is merged (see Question 1).

## Code ownership

The new logic is in a new PLAN module, `app/tools/schedule_edits.py`. The checker (`app/tools/checker.py`, DATA) and the solver are **not changed**: the module only calls `checker.check`. It builds the `SolveProblem` itself, the same way `planning._problem` does, so `planning.py` (DATA) isn't touched either. Arjun reviews that it uses the checker correctly.

## Questions

## Question 1
How is this delivered?

A) In the same working copy as the direct edits, so one `docs/direct-edits` pull request holds both. One review, before the deadline (recommended)

B) On its own branch, `u3/course-edits`, after `docs/direct-edits` is merged. Two reviews

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat)

## Steps

- [x] 1. **Models** (`app/models/planning.py`).
  - `Schedule` gets four fields, all with defaults, so stored sessions still load: `edited: bool = False`, `added: list[CourseId]`, `warnings: list[str]` and `no_longer_met: list[str]` (each ≤ 40 items).
  - New `ScheduleEdit(schedule, refused: str | None)`.
  - New `SectionGroup(group, sections, clashes_with)`.
- [x] 2. **Edit logic** (`app/tools/schedule_edits.py`, no model calls).
  - `groups(course, kept)`: the enrollment groups and what each clashes with.
  - `add(schedule, course, group, problem)`: BR-31, then a check.
  - `remove(schedule, course_id, problem)`: BR-33, then a check.
  - `sort(violations)`: BR-30. SCH-01 and SCH-02 refuse; SCH-05, 08 and 09 warn; SCH-03, 04, 06 and 07 are "no longer met"; SCH-10 to 12 are dropped.
  - Each result is a new `Schedule` with `edited = true` (BR-32). Rule codes become plain sentences for the student, and the codes go to the trace.
- [x] 3. **Service** (`app/service.py`).
  - `add_course(session_id, course_id, group=None)`, `remove_course(session_id, course_id)` and `course_groups(session_id, course_id)`.
  - Each one checks ownership (`require_catalog_course`, a kept schedule must exist), builds the problem from the session's interpretation and completed courses, applies the edit and, unless refused, saves `active_schedule`.
  - Each one adds the course to the interpretation's pins or exclusions through `planning.apply_changes` (BR-35, which is BR-12).
  - Each one records a trace span with the course, sections and rule codes (US-26).
  - A refused edit raises nothing and saves nothing: it returns `refused` with the reason.
- [x] 4. **UI** (`app/ui/schedules.py`).
  - Once the kept schedule is edited, it shows as its own first tab, "Yours · edited", because it no longer matches A, B or C.
  - In the kept schedule's card:
    - an "Add a course" box (a search over `service.list_courses`);
    - a remove button on each course row;
    - "Change sections" on each course, listing its groups with what they clash with;
    - the badge "Edited by you";
    - the warnings in orange and "No longer met" in grey. "Checked" shows only with no warnings.
  - "Keep Schedule A/B/C" asks a second time when the kept one is edited (BR-34).
  - The Syllabi menu says where to add and remove courses.
- [x] 5. **Example tests.**
  - `tests/planner/test_schedule_edits.py` covers every BR-30 group with real catalog fixtures:
    - a clash refused, and nothing saved;
    - a prerequisite warning;
    - "No class on Fri" no longer met;
    - SCH-10 ignored;
    - the last course refused;
    - a group switch;
    - pins and exclusions after an edit;
    - a later "Find schedules" keeping an added course.
  - In the service: documents and deadlines of a removed course are hidden, and shown again when it is added back (DEC-51).
  - UI tests (`tests/ui/`): the add box, the remove button, the badge and warnings, the edited tab, the second click before keeping another schedule.
- [x] 6. **Property tests** (PBT-02, PBT-03).
  - Round trips: `ScheduleEdit`, `SectionGroup`, and `Schedule` with the new fields. The `SessionState` generator includes edited schedules.
  - For any kept schedule and catalog course:
    - an accepted add never has an SCH-01 or SCH-02 violation;
    - a refused add leaves the schedule unchanged;
    - adding then removing a course gives back the same course list;
    - removal never leaves zero courses.
- [x] 7. **Checks.** Run the full test suite, `ruff check`, `ruff format --check`, `mypy` and the boundary tests (the UI calls only `service`). Check in a browser with fakes in all three themes.
- [x] 8. **Records.**
  - Add a U3 code summary section and `component-methods.md` return types as built.
  - Add the code generation and the review request to `audit.md`, and update `aidlc-state.md`.
  - Run the standing rule 1 check.
  - Record any decision made while coding in this plan before going on.

## Decisions made during code generation

Each one is also written into the design documents named.

| ID | Decision | Why | Documents |
|---|---|---|---|
| G1 | A section choice is one section of each component from one enrollment group. `add_course` takes the chosen section IDs, not a group number | In the catalog one group can hold several lectures (CS 4780 has LEC 001 and 002 in group 1), so a group number doesn't name a choice | BR-31, `component-methods.md`, `services.md` |
| G2 | `schedule_edits` has its own clash test, written from SCH-01 in the U2 business rules. It is used only to order the choices and to explain a refusal; the checker still decides | The checker's helper is private to DATA's module | Module docstring |
| G3 | For the check only, courses the student added are not counted as named | Otherwise pinning them (BR-35) would hide the SCH-09 warning for a completed course, against Q3:A | BR-35 |
| G4 | In "Change sections", choices that clash are shown but can't be picked | They would be refused anyway (BR-30); this says why before the click | This plan |
| G5 | "Edited by you" is a blue badge and "Added by you" a gray one | These colors already follow each theme | This plan |
| G6 | A course's section choices are read once for each set of kept sections and kept in the page's store | The popover's content runs on every page run, and each read is a traced request | This plan |
| G7 | README section 6 gains a paragraph on editing the kept schedule | The README describes what is built | README |

## Verification (2026-12-16, in a copy of the project with fakes)

- 937 tests passed and 47 were skipped (the database tests). The 25 new tests are 14 example tests of the edits, 6 for the page and 5 property tests.
- `ruff check` is clean. `ruff format --check` flags only `technical-environment.md`, as before. `mypy` is clean except the stubs that were missing before.
- Browser, with the fake catalog, in the light and dark themes. Checked:
  - CS 4786 added through the "Add a course" box: the "Yours · edited" tab, the "Edited by you" badge, the warnings, "Added by you";
  - the "Change sections" choices;
  - the Remove buttons.
- Not checked: the real FA26 catalog in Postgres with pgvector, and the real models.

## Requirements impact (standing rule 1)

None beyond the approved design.

Approval prompt: **Request Changes** / **Approve & Continue** (answer Question 1 in this file)
