# Course Edits in the Kept Schedule: Design Plan and Questions

**Raised by**: Saifei, 2026-12-16: "same as for deadline, can I manually add or remove courses". **Deadline**: 2026-12-16
**Owner**: Saifei (PLAN: kept schedule and session state). Reuses the checker (CK-1, DATA, Arjun) unchanged.
**Status**: all six questions answered, and the answers were checked for contradictions (below). Design approved by Saifei 2026-12-16. Steps 1 to 5 done 2026-12-16, except BR-35, which waits for `course-edits-clarification-questions.md`. Then step 6. Requirements, stories and design documents change only after that, and code only after a code plan is approved.

## The problem

The schedule a student keeps comes from the solver and passes the checker (FR-ELG-08). Its course list drives:

- which syllabi can be uploaded (FR-SEL-02);
- the deadlines shown;
- the week-ahead alert;
- the calendar export.

The only way to change it today is to plan again and keep another schedule. In real life a student adds a course the plan didn't pick, or drops one. As with deadlines (DEC-45), the student needs to say what is actually true.

## Requirements this touches (standing rule 1)

| Requirement | Conflict |
|---|---|
| FR-SEL-01 | The active schedule is one the student picked from the solver's. A schedule the student edited is new |
| **NFR-COR-01** | "Zero hard-rule violations in any displayed schedule." An edit the student makes can break a rule, for example by adding a course whose prerequisites aren't met. **Must change**, see Question 3 |
| FR-ELG-08 | Says the checker re-validates schedules before they are shown. It still runs after each edit; only what happens to a violation is new |
| NFR-SEC-15 | "No unvalidated schedule may be shown as verified." Kept: an edited schedule with a warning is never labeled checked |
| Stories | A new story, US-26 (add or remove a course in my kept schedule). US-09 gains a criterion |

## Proposed decisions

| ID | Decision |
|---|---|
| DEC-50 | The student can add a catalog course to the kept schedule, or remove one. After each change, the checker runs again on the rules that don't depend on a request (Question 3). The schedule is labeled "Edited by you". While a warning remains, the warning shows and the schedule is never labeled checked (Question 1:A) |
| DEC-51 | Removing a course hides its syllabi and deadlines. They stay in the database and come back if the course is added again (Question 2:A). This already follows from FR-SEL-02, because documents and deadlines are read by the kept schedule's courses |
| DEC-52 | Adding a course picks its first enrollment group that clashes with nothing kept, and the student can switch groups. Proposed schedules A, B and C stay; keeping one of them replaces the edited schedule after a warning (Questions 4:A and 6:A; renumbered when written into `requirements.md`). Each edit is recorded in the trace (US-26), and session state keeps the edited schedule and which courses the student added |

## Questions

Answer each question by putting a letter after its `[Answer]:` tag in this file. Questions 1 to 5 were asked in chat, which the AI-DLC question format guide does not allow. Their answers are copied here so that the file holds the record. From now on, questions are asked only in files.

## Question 1
How does a manual change work?

A) Edit, then check it: the checker runs again and shows problems as warnings

B) Re-solve around the change: adding pins the course, removing excludes it

C) Change only the course list for syllabi and deadlines, not the schedule

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat)

## Question 2
What happens to a removed course's syllabi and deadlines?

A) Hidden, and restored if the course is added again

B) Deleted, after asking to confirm

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat)

## Question 3
Which checker rules may an edit break? The checker's rules are SCH-01 to SCH-12 (U2 business rules).

A) **Refuse** what can't be true of a real timetable: two classes at the same time (SCH-01), a missing lecture or section (SCH-02), and a course not in the catalog. **Allow with a warning** what an instructor or adviser can allow: missing prerequisites (SCH-05), cross-listed or forbidden pairs (SCH-08), and a course already completed (SCH-09). **Show as "no longer met"** the rules from the request: credit range (SCH-03), day and time limits (SCH-04), named courses (SCH-06) and topic counts (SCH-07). NFR-COR-01 then applies to the schedules CoursePilot proposes, and an edited schedule shows every warning (recommended)

B) Allow everything, with warnings, including time conflicts

C) Refuse every hard rule, so an edited schedule is always fully valid

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat)

## Question 4
A course has one or more parts (lecture, discussion, lab), each with several sections. How are they chosen when adding?

A) CoursePilot picks the first enrollment group whose sections clash with nothing already kept. The student can switch to another group from a list, and the choice is checked again (recommended)

B) The student always picks every section by hand

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat)

## Question 5
Where are courses added and removed?

A) On the Plan page, in the kept schedule's card: an "Add a course" search and a remove button on each course row. The Syllabi menu lists the courses and links there (recommended)

B) In the Syllabi menu in the sidebar

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat)

## Question 6
What happens to the other proposed schedules (A, B, C) after an edit?

A) They stay as they were, to compare. Keeping one of them replaces the edited schedule after asking "Your changes to the kept schedule will be lost" (recommended)

B) They are cleared once the kept schedule is edited

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat: "A". An earlier reply, "Also, you should follow the AL-DLC", was not a choice)

## Check of the answers (question format guide)

No contradictions. Q1:A (edit, then check) and Q3:A (refuse a time clash) agree: the check runs before the edit is saved, and a refused edit changes nothing. Q4:A (the first group that clashes with nothing) and Q3:A agree too: if every group of a course clashes, adding it is refused with the reason.

The answers leave three gaps. This design fills them as follows. Change any of them before approving if you disagree:

1. **SCH-10 to SCH-12 don't apply to an edited schedule.** These rules describe how the solver fills a schedule. A course the student adds is never labeled solver-chosen. Removing a solver-chosen course is allowed.
2. **The last course can't be removed.** Instead the student sees: "Keep at least one course. To start over, plan again."
3. **Preferences shown "no longer met"** are the ones from the request the schedule was solved for: its interpretation stays in the session.

## Steps after approval (design)

- [x] 1. `requirements.md`: add DEC-50 to DEC-52 and FR-SEL-04 (add and remove); amend NFR-COR-01 and FR-ELG-08 as Question 3 decides; amend the Tier tables
- [x] 2. `stories.md`: add US-26, with criteria for adding, removing, warnings, hidden and restored syllabi, and the "Edited by you" label. Add a criterion to US-09. Update the coverage table and the persona map
- [x] 3. Application design: new service actions `add_course(session_id, course_id, group=None)`, `remove_course(session_id, course_id)` and `course_sections(course_id)`. A flow in `services.md`, and UI-1 in `components.md`
- [x] 4. U3 functional design (session state, owned by PLAN): the edited schedule, the `edited` flag and the added courses. Business rules for edits, grouped by checker rule as Question 3 decides
- [x] 5. `aidlc-state.md`, `audit.md`, standing rule 1 check
- [x] 6. Code generation plan written 2026-12-16: `construction/plans/course-edits-code-generation-plan.md`, waiting for approval

Approval prompt: **Request Changes** / **Approve & Continue**
