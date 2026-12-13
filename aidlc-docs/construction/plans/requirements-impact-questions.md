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
| 4:A | Nothing yet. The demo script is updated after the real ingestion run, in U1 |
| 5:A | `COURSE_TERM` in requirements.md, stories.md, technical-environment.md and README, plus the application design so it matches. DEC-26 to DEC-28 in the README |

# Round 2: U0 code generation

## Question 6
PyPI's Linux build of PyTorch brings in several gigabytes of NVIDIA libraries that CoursePilot never uses. Measured on 2026-12-13: the image is 10.3 GB, and building it nearly filled a laptop that had 26 GB free. The CPU-only build is published on PyTorch's official index (`download.pytorch.org/whl/cpu`), but NFR-SEC-10 says packages come only from PyPI. Which should the image use?

A) Allow PyTorch's official index for the `torch` package only, still pinned and hash-checked in `uv.lock`, and amend NFR-SEC-10 (recommended: a much smaller image and faster builds)

B) Keep PyPI only. No requirement change, but a much larger image

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Allow PyTorch's official CPU index (`download.pytorch.org/whl/cpu`) for the `torch` package only, pinned and hash-checked in `uv.lock`, and amend NFR-SEC-10 with that single exception and its reason. A 10 GB image that nearly fills a laptop disk would stop teammates from running the product, which the assignment requires each of us to do. The official PyTorch index is the publisher's own source, and every other package still comes only from PyPI.

**Applied 2026-12-13:** DEC-32, NFR-SEC-10, tech-stack-decisions.md, `pyproject.toml`, `uv.lock`, README. No user story is affected. The image is now 2.33 GB.
