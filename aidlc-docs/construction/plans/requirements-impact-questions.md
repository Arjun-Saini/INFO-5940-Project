# Requirements Impact Questions

Required by the team standing rule of 2026-12-13: when a document change affects the requirements or user stories, ask before editing them. **None of these block the U0 design approval.** Questions 1 to 3 are needed before the U1 and U2 designs.

## Question 1
Cornell lists corequisites in a separate field. CS 3110 shows "CS 2110 or equivalent" as its prerequisite and lists CS 2800 only as a corequisite, so a student without CS 2800 could get `met`. Should ingestion treat corequisite text as part of the prerequisite text? This affects DEC-19, FR-ING-02, US-17 and US-18.

A) Yes. Join both fields. Any course with corequisite text then becomes `needs_confirmation` (recommended)

B) No. Read only the prerequisite field, and show the corequisite text as a note

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Join both fields. A corequisite is a real requirement, and reading only the prerequisite field gives a false `met` for CS 3110, which NFR-COR-02 forbids. Courses with corequisite text become `needs_confirmation`, and the corequisite wording is shown as the reason.

## Question 2
DEC-27 stops the solver from *adding* a cross-listed twin. What if the student *names* both, for example CS 4820 and CS 5820, or names a course they have completed? This affects FR-ELG-03, FR-ELG-08 and US-03.

A) Never schedule both twins, and never schedule a completed course unless the student names it. Both are hard rules in the solver and the checker (recommended)

B) Apply the rule only to courses the solver adds

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Never schedule both twins, and never schedule a completed course unless the student names it, as hard rules in both the solver and the checker. A schedule with CS 4820 and CS 5820 is never valid for a student, whoever added the courses.

## Question 3
FR-ING-01 says the raw export is saved in `data/`, which is committed. The raw data includes instructor names and NetIDs. What should be saved?

A) Save the export with instructor details removed (recommended, because NFR-SEC-16 says the app collects no NetIDs or names)

B) Save the export unchanged

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Remove instructor names and NetIDs before saving. `data/` is committed to a public repository, and NFR-SEC-16 says the app collects no names or NetIDs.

## Question 4
The stories and the demo script use CS 4780, CS 4782, CS 4740 and an anchor of August 26. In the real FA26 data none of those courses is offered, and all 71 lecture sections start on Monday, August 24. When should the stories change?

A) After the real ingestion run, update the demo script and its expected results using checked data. Leave the other stories' examples as illustrative, as `stories.md` already says they are (recommended)

B) Update every example in every story after ingestion

X) Other (please describe after [Answer]: tag below)

[Answer]: A — After the real ingestion run, update the demo script and its expected results using checked FA26 data (for example CS 3780 instead of CS 4780, and the August 24 anchor). Other stories keep their examples as illustrative, as `stories.md` already states.

## Question 5
The team already approved renaming `TERM` to `COURSE_TERM` (U3, 2026-12-10), but `requirements.md`, `stories.md`, `technical-environment.md` and the README still say `TERM`. The README also does not mention DEC-26 to DEC-28. Should these be updated?

A) Yes, update all four (recommended)

B) Update only `requirements.md` and `stories.md`

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Update all four, so the documents match the code (`COURSE_TERM`) and the README reflects DEC-26 to DEC-28.

## Applied 2026-12-13

| Question | Applied to |
|---|---|
| 1:A | DEC-29, DEC-19, FR-ING-02, NFR-TEST-05(d), US-04, US-17, US-18, README section 7 |
| 2:A | DEC-30, FR-ELG-03, FR-ELG-08, NFR-TEST-05(a), US-03, README section 7 |
| 3:A | DEC-31, FR-ING-01, US-17, technical-environment.md section 2, README section 7 |
| 4:A | Demo script in stories.md, updated in U1 after the real run. The named course is CS 3700, because CS 4820 meets on Fridays. Exact schedules wait for the real solver |
| 5:A | `COURSE_TERM` in requirements.md, stories.md, technical-environment.md and README, plus the application design so it matches. DEC-26 to DEC-28 in the README |

# Round 2: U0 code generation

## Question 6
PyPI's Linux build of PyTorch brings in several gigabytes of NVIDIA libraries that CoursePilot never uses. Measured on 2026-12-13: the image is 10.3 GB, and building it nearly filled a laptop that had 26 GB free. The CPU-only build is published on PyTorch's official index (`download.pytorch.org/whl/cpu`), but NFR-SEC-10 says packages come only from PyPI. Which should the image use?

A) Allow PyTorch's official index for the `torch` package only, still pinned and hash-checked in `uv.lock`, and amend NFR-SEC-10 (recommended: a much smaller image and faster builds)

B) Keep PyPI only. No requirement change, but a much larger image

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Allow PyTorch's official CPU index (`download.pytorch.org/whl/cpu`) for the `torch` package only, pinned and hash-checked in `uv.lock`, and amend NFR-SEC-10 with that single exception and its reason. A 10 GB image that nearly fills a laptop disk would stop teammates from running the product, which the assignment requires each of us to do. The official PyTorch index is the publisher's own source, and every other package still comes only from PyPI.

**Applied 2026-12-13:** DEC-32, NFR-SEC-10, tech-stack-decisions.md, `pyproject.toml`, `uv.lock`, README. No user story is affected. The image is now 2.33 GB.

# Round 3: U1 design

Found by profiling the real FA26 CS catalog on 2026-12-13. `requirements.md` and `stories.md` have not been changed.

## Question 7
15 of the 86 CS courses have sections at Cornell Tech in New York City, and 10 of those (for example CS 5785 and CS 5787) are taught only there. Nothing in the requirements stops a schedule from giving an Ithaca student a class in New York. "2 ML electives" could pick one, because they get the `ml` tag. What should ingestion do?

A) Keep only sections in Ithaca. Skip the 10 courses that have none left, and list them in the run's report (recommended). Adds a decision and changes FR-ING-01, FR-ING-02 and US-17, which say every course and section is pulled

B) Keep everything, and show the location on each section

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Keep only Ithaca sections, skip the courses that have none left, and list them in the run report. Our users are Ithaca undergraduates, and a schedule that puts a class in New York City would be wrong even though every rule passed.

## Question 8
31 CS courses have an enrollment note in a separate field, and 28 of those limit or prioritize who can enroll, such as "Enrollment limited to: Computer Science majors" (CS 3700, CS 4820) or "Enrollment limited to: Doctor of Philosophy (PhD) students" (CS 6172). The app does not ask for a student's major or year, so it cannot check them. Today they would be dropped, and a student could be shown as eligible with no warning. What should happen?

A) Save the note and show it as written with the course. It does not change eligibility or what the solver picks (recommended). Adds to FR-ING-02, FR-ELG-05, US-03 and US-17, and Elise shows the note in U5

B) Same as A, and these courses also give `needs_confirmation`. Safer, but CS 4820 and others would be ranked lower even for CS majors

C) Ignore the field

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Save the enrollment note and show it as written with the course, without changing eligibility or the solver's choices. We don't ask for major or year, and our personas are CS majors, so making CS 4820 and similar courses `needs_confirmation` (B) would penalize exactly the students we serve. Showing the note means nobody is told they are eligible with no warning.

## Question 9
6 CS courses list "forbidden overlaps", courses that cannot both count for credit. For example, CS 3780 lists ECE 3200, ORIE 3741 and STSCI 3740, and CS 1110 lists CS 1112. DEC-30 covers only cross-listed courses, so a schedule could hold CS 1110 and CS 1112 together. What should happen?

A) Save the list and treat it like cross-listing in DEC-30: never both in a schedule, and never one the student has already covered by completing the other, unless they name it (recommended). Changes DEC-30, FR-ING-02, FR-ELG-03, FR-ELG-08, NFR-TEST-05(a), US-03 and US-17

B) Ignore the field

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Treat forbidden overlaps like cross-listing in DEC-30: never both in a schedule, and never one the student has already covered by completing the other, unless they name it. A schedule with CS 1110 and CS 1112 together breaks a real catalog rule, so it should be a hard rule in both the solver and the checker.

## Question 10
FR-ING-07(a) compares course codes "after normalizing cross-listings", so a rule could use CS 5780 where the text says CS 3780. With the structure check added in DEC-26, comparing codes exactly as written is simpler and stricter, and no real text needs the looser version. Should the requirement change?

A) Yes, compare codes exactly as written (recommended). Changes FR-ING-07(a) only

B) No, accept a cross-listed twin in the rule

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Compare course codes exactly as written. With the structure check from DEC-26, this is simpler and stricter, and no real FA26 text needs the looser version.

**Applied 2026-12-13:**

| Question | Applied to |
|---|---|
| 7:A | DEC-33, FR-ING-01, US-17, README section 7 |
| 8:A | DEC-34, FR-ING-02, FR-ELG-05, US-03 (with a UI item for U5), US-17, README section 7 |
| 9:A | DEC-35, FR-ING-02, FR-ELG-03, FR-ELG-08, NFR-TEST-05(a), US-03, US-17, README section 7 |
| 10:A | DEC-36, FR-ING-07(a) |

# Round 4: U2 design

Questions 11 and 12 carry the team's proposals from the U1 review (2026-12-13). Each lists the exact requirement changes. `requirements.md` and `stories.md` have not been changed.

## Question 11
CS 5700, CS 5789 and CS 5820 list no prerequisites, but their cross-listed twins (CS 3700, CS 4789 and CS 4820) do. The requirements say a course with none listed is always `met`. The team proposed `needs_confirmation` with the twin's text as the reason, never `met`. Should the requirements change to say so?

A) Yes (recommended, the team's proposal). Adds a decision and changes DEC-19, FR-ING-08, NFR-COR-02, NFR-TEST-05(c) and US-04. The limit is that twins in subjects we do not ingest cannot be seen

B) No, keep `met` for every course with none listed

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Yes. A course with no prerequisites listed while its twin has some is far more likely a catalog gap than a truly open course, and giving `met` would be a false `met` through the back door (NFR-COR-02). Showing the twin's text as the reason tells the student exactly what to check. The limit (twins in subjects we don't ingest) should be stated in the requirements and README.

## Question 12
DEC-16 pre-selects every course with a trusted topic tag, whatever its level. For `ml`, 8 of the 12 pre-selected courses are level 5000 or higher. The team proposed pre-selecting only levels 1000 to 4000, as in DEC-27. Should the requirements change to say so?

A) Yes (recommended, the team's proposal). Higher-level courses are listed, unselected, and can be selected. Changes DEC-16, US-02 and step 2 of the demo script, where CS 3780, CS 4744, CS 4787 and CS 4789 stay pre-selected. The code change is in the planner, so Saifei approves it with the rest of U3

B) No, keep pre-selecting every trusted tag

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Yes. Pre-selection should follow the same 1000–4000 rule as solver fill (DEC-27), because our users are undergraduates; the prototype showed all 3 demo schedules picking PhD-level CS 6758 otherwise. Higher-level courses stay listed and can be selected. Saifei approves the planner change with the rest of U3.

## Question 13
Rules use course codes exactly as written (DEC-36). Suppose a rule asks for CS 3780 and the student completed CS 5780, its cross-listed twin. The requirements do not cover this, and read literally the result is `unmet`, which would hide the course. What should it be?

A) `needs_confirmation`, with a reason that names both courses (recommended). It never claims eligibility, and it does not rule out a student who probably qualifies. Adds a decision and changes FR-ELG-01 and US-04

B) `met`, because cross-listed courses are the same class

C) `unmet`

X) Other (please describe after [Answer]: tag below)

[Answer]: A — `needs_confirmation`, naming both courses. Completing a cross-listed twin very likely satisfies the rule, so `unmet` would wrongly hide the course, but we compare codes exactly (DEC-36) and never claim eligibility we haven't verified, so `met` is not allowed either.

**Applied 2026-12-13:**

| Question | Applied to |
|---|---|
| 11:A | DEC-37, DEC-19, FR-ING-08, NFR-COR-02, NFR-TEST-05(c), US-04, README section 7 and known limitations |
| 12:A | DEC-38, DEC-16, US-02, demo script steps 2 and 4, README section 7. The code change waits for Saifei, with the rest of U3 |
| 13:A | DEC-39, FR-ELG-01, NFR-TEST-05(c), US-04, README section 7 |

## Final Document Check, 2026-12-16

Found while checking that `requirements.md` and `stories.md` match what was built (Build and Test of 2026-12-16 on `388f0db`). Nothing in those two files has been changed yet.

## Question 14
FR-PLN-08 (Tier 3, SHOULD) and its story US-10 ("Enter completed courses in chat") were never built: completed courses are entered only in the sidebar's Completed menu. Neither file marks them deferred, unlike the items of DEC-48. This affects `requirements.md` (FR-PLN-08, DEC-48, §10) and `stories.md` (US-10, the coverage note).

A) Mark FR-PLN-08 and US-10 deferred past December 16 under DEC-48, and list them in the README as future work (recommended)

B) Leave them as they are

X) Other (please describe after [Answer]: tag below)

[Answer]:

## Question 15
`requirements.md` §10 still lists FR-SEL-04 as "Added 2026-12-16, designed before code". The course edits are now built and approved (`79e9575`). This affects `requirements.md` §10 only.

A) Change it to "Added 2026-12-16, designed before code, and built (course edits, approved 2026-12-16)" (recommended)

B) Leave it as it is

X) Other (please describe after [Answer]: tag below)

[Answer]:

## Question 16
The note under the demo script in `stories.md` says "Optional Tier 2 additions once they are built: 'swap out the 8am' (US-07) ... the follow-up 'when is it due?' (US-13)". Both are built (U3 Tier 2, approved 2026-12-16), except the query rewriting part of US-13 (DEC-48). This affects `stories.md` only.

A) Say that US-07 and the US-13 follow-up are built and can be shown after steps 4 and 8, and keep "What's due this week?" (US-16) as deferred (recommended)

B) Leave it as it is

X) Other (please describe after [Answer]: tag below)

[Answer]:
