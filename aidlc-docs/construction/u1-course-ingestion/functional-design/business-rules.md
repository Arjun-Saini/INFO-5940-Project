# U1 Business Rules

## Catalog

| ID | Rule | Source |
|---|---|---|
| ING-01 | Only listed fields are copied from the source. Instructor names and NetIDs never leave the adapter | DEC-31 |
| ING-02 | A field the source does not return is stored as missing. An empty field is stored as empty | FR-ING-02 |
| ING-03 | An invalid course is skipped whole, never loaded partly | MC-05 |
| ING-04 | Each enrollment group gets a number, starting at 1, and its sections carry that number | U0 decision 6 |
| ING-05 | A section's dates are its earliest start and latest end. Meetings at the same time are merged into one with all their days. This can overstate when a section meets, never understate it | CS 2850 meets in three date ranges |
| ING-06 | A section with no set time has no meetings. It is still a section | 300 such sections in FA26 |
| ING-07 | A course's credits are the lowest minimum and highest maximum across its enrollment groups | FR-ING-02 |
| ING-08 | Only sections in Ithaca are kept. An enrollment group with a section anywhere else is dropped whole, so a discussion is never left without its lecture. A course with none left is skipped and reported | DEC-33 |
| ING-09 | Enrollment limits are saved as written and shown as a note. They do not change eligibility | DEC-34 |
| ING-10 | The courses in the forbidden overlap field are saved. The course itself is left out | DEC-35 |

## Trust gate

| Check | Passes when | Reason given on failure |
|---|---|---|
| (a) | Every course code in the text is in the rule | "MATH 1920 in source, not in rule" |
| (b) | Every course code in the rule is in the text | "CS 9999 in rule, not in source" |
| (c) | The text has no phrase from `UNEXPRESSIBLE_PHRASES`, and "equivalent" appears only if the rule has a `course_or_equiv` | "permission of instructor" |
| (d) | The score is at least `DERIVE_CONFIDENCE_THRESHOLD` | "model score 0.71 is below 0.8" |
| (e) | The answer is a valid rule | "no valid rule was derived" |
| (f) | The structure parser succeeds and its rule equals the model's | "and/or structure does not match the source", or why the text cannot be parsed |

`UNEXPRESSIBLE_PHRASES` starts as: permission of (the) instructor, consent of (the) instructor, corequisite, co-requisite, concurrent enrollment, concurrently, recommended, background equivalent to, minimum grade, grade of, level or above, majors, experience, familiarity, coursework, foundation in.

| ID | Rule | Source |
|---|---|---|
| ING-11 | Codes are compared as written. A cross-listed twin in the rule fails (a) and (b) | DEC-36 |
| ING-12 | Text with any course code is never **none** | DEC-19 |
| ING-13 | A course with corequisite text is never **none** and never trusted | DEC-29 |
| ING-14 | Only the gate, run at load time, can mark a rule as trusted | NFR-COR-02, MC-04 |
| ING-15 | Prerequisite status and rules never use the course description | MS-01 |

## Derived records

| ID | Rule | Source |
|---|---|---|
| ING-16 | A saved result is reused only if the kind, input text, model and prompt version are all unchanged | FR-ING-10 |
| ING-17 | For tags, the vocabulary is part of the input | FR-ING-04 |
| ING-18 | Tags outside `TOPIC_TAGS` are never stored. A repeated tag keeps its highest score | FR-ING-04 |
| ING-19 | A tag scored below the threshold is kept and marked uncertain | FR-ING-09 |
| ING-20 | If the model's rule is invalid twice, "no valid rule" is saved as its answer, and check (e) fails. A call that never finished (Ollama stopped or timed out) is not saved. Invalid tags are not saved either, because an empty list would look like "no tags fit" | FR-ING-10 |
| ING-21 | The other checks still run when there is no valid rule, so the reason names the wording, such as "permission of instructor" | US-04 |
