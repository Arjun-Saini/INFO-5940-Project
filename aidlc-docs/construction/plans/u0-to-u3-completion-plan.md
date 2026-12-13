# Completion Plan: U0 to U3

**Stage**: CONSTRUCTION - Functional Design (planning and questions)
**Units**: U0 Foundation (remaining), U1 Course Ingestion, U2 Eligibility and Solver, U3 Planner, Router and Memory (remaining)
**Requested by**: Arjun (DATA owner), 2026-12-13. Final deadline: 2026-12-16.

## Plan

- [x] Load the stage rules, requirements, unit definitions, contracts, U3 design and existing code
- [x] Run the offline tests: 252 pass, 14 skipped (need Postgres)
- [x] Check the live Class Roster API for FA26
- [x] Collect and check the answers below (2026-12-13; no contradictions. Ollama and Docker confirmed ready after Question 6 was answered)
- [x] Carry Questions 4, 5 and 7 back to the requirements and user stories (DEC-26 to DEC-28)
- [ ] **U0 remaining**: project-wide NFR requirements, NFR design, missing tables, `derived` models, embeddings, Docker and Compose, dependency scanner, SBOM and `gitleaks` setup
- [ ] **U1**: functional design, NFR design, code plan, code and tests, real FA26 ingestion run
- [ ] **U2**: functional design, code plan, code and tests, against the fixture catalog and then U1's data (IP-1)
- [ ] **U3 remaining**: connect the real solver (IP-2), rerun the live tests, then close the open code review gate
- [ ] Tier 2 for U1 to U3: on hold until every unit's Tier 1 and Build and Test are done (Question 1)

## What the real FA26 data shows

Pulled 2026-12-13 from `classes.cornell.edu/api/2.0`: 86 CS courses and 58 MATH courses.

| # | Finding | Effect on the design |
|---|---|---|
| 1 | CS 4780 is not offered. The ML course is CS 3780 (cross-listed as CS 5780) | The demo script and README examples must change (IP-1 allows this) |
| 2 | The approved trust gate compares course codes only. If the model turns "CS 2110 and CS 2800" into an `or`, every check passes, and a student could get a false `met` | Question 4 |
| 3 | 36 of 86 courses have an empty prerequisite field, which counts as `met` for everyone (DEC-19). They include PhD seminars, the MEng internship and independent research | Question 5 |
| 4 | Corequisites are in a separate field. CS 3110 lists CS 2800 only there | Planned: join it to the prerequisite text, so the gate marks the course uncertain |
| 5 | Some text has no course codes or is conditional: "a minimum grade of A-", "a 3000 level or above MATH course", "for Computer Science majors: ..." | Planned: add this wording to the gate's inexpressible phrases |
| 6 | Many courses have a twin, such as CS 4820 and CS 5820 | Planned: the solver and checker never combine cross-listed courses, or a course already completed |
| 7 | Responses include instructor names and NetIDs | Planned: drop them before caching, because `data/` is committed |

## Questions

Fill in the letter after each `[Answer]:` tag.

## Question 1
How much does "fully completing U3" cover? Tier 1 is the demo path. Tier 2 adds the workload signal, requirement categories, infeasibility explanations, the conversation summarizer, and the evaluation suites for these units.

A) Tier 1 for U0 to U3 first, then Tier 2 for U1 to U3 in the time left (recommended). U4 and U5 are not started, so the team gets a working solver as early as possible

B) Tier 1 for U0 to U3 only, plus closing the U3 review

C) Tier 1 and Tier 2 of each unit before moving to the next one

X) Other (please describe after [Answer]: tag below)

[Answer]: B — Tier 1 only for U0 to U3, plus closing the U3 review. With 3 days left, U4 (materials and deadlines) and U5 (UI) are still needed for the Tier 1 demo, and Build and Test must run before Dec 16. The team decided to spend the remaining time on Tier 1 across all units rather than Tier 2 here. Tier 2 for U1 to U3 starts only if every unit's Tier 1 and Build and Test are done, and anything not built is carried back to the requirements and stories as deferred.

## Question 2
How should the approval gates run? Keeping every gate means roughly 12 or more approvals.

A) One combined design and code plan approval per unit, then one code review per unit, as was done for U3 (recommended)

B) Keep every stage gate separate, as in the execution plan

C) One design and code plan approval covering U0 to U2 together, then one code review per unit

X) Other (please describe after [Answer]: tag below)

[Answer]: X — Keep a separate artifact for every stage the execution plan calls for, but use three gates per unit: (1) one approval covering that unit's design stages (Functional Design, plus NFR Design where the plan runs it), (2) the code generation plan, and (3) the code review after we run the code. Code Generation keeps its two approvals (plan, then code) as the assignment requires, and every stage still appears in audit.md, while the number of gates stays manageable before Dec 16.

## Question 3
U0 is shared by the team and U3 belongs to Saifei. U3's code review gate is still open. Who approves this work?

A) I approve U0, U1 and U2. Saifei approves U3 and any change to U3's code

B) I approve all four units, and the team has agreed to this

X) Other (please describe after [Answer]: tag below)

[Answer]: X — Arjun drives the coding agent for U0 to U2 this session, but every approval is a team decision: each gate's documents are posted to the group chat, and the approval recorded in audit.md names who reviewed it. Saifei reviews and approves the U3 code review gate and any change to U3's code (including connecting the real solver). U0 is shared, so its gates need a review from at least one other teammate before approval.

## Question 4
Should the trust gate also check the and/or structure (finding 2)? This extends approved requirement FR-ING-07.

A) Yes. Python reads the and/or structure separately, and the rule is trusted only if it matches the model's. Ambiguous text such as "A or B and C" becomes uncertain (recommended, because NFR-COR-02 requires zero false `met`). More courses will show `needs_confirmation`

B) No. Keep the gate as approved, and measure the errors in evaluation

X) Other (please describe after [Answer]: tag below)

[Answer]: A — Yes. Python parses the and/or structure independently, and a rule is trusted only if it matches the model's tree; ambiguous text such as "A or B and C" becomes uncertain. NFR-COR-02 requires zero false `met`, and finding 2 shows the approved gate can't guarantee that. More `needs_confirmation` results are an acceptable cost. Please carry this back to FR-ING-07 and the user stories.

## Question 5
Which courses may the solver add by itself to reach the credit range (finding 3)? Courses the student names are always allowed.

A) Levels 1000 to 5000 only, never independent study, internship, project-only or seminar courses (recommended)

B) Levels 1000 to 4000 only, with the same exclusions

C) Any eligible ingested course, as DEC-22 says now

X) Other (please describe after [Answer]: tag below)

[Answer]: B — Levels 1000 to 4000 only, and never independent study, internship, project-only or seminar courses, and never a cross-listed twin of a chosen or completed course. Our personas are undergraduates, and many 5000-level courses are graduate or MEng courses that need permission, so the solver shouldn't add them on its own. A student can still name a 5000-level course explicitly. Please carry this back to DEC-22.

## Question 6
Ollama, Docker and Postgres were not found on this laptop (16 GB of memory). Ingestion needs Ollama with `qwen3:8b` (about a 5 GB download), and the database tests need Postgres. How should these be set up?

A) You install Ollama and Docker Desktop using Homebrew, and pull the two models

B) I will install them myself. Build and test offline until I say they are ready

C) Another teammate will run ingestion and the live tests. Only build and test offline here

X) Other (please describe after [Answer]: tag below)

[Answer]: B — I will install Ollama and Docker Desktop myself now (they need installer and admin prompts) and pull `qwen3:8b` and `llama3.2:3b`. Build and test offline until I confirm they are ready, then run the real FA26 ingestion and the database and live tests.

## Question 7
Requirement categories (Tier 2) are extracted from the official CS major checklist PDF, which is not in the repo. Where should it come from?

A) I will add it at `data/requirements/cs-major-checklist.pdf`

B) Find the current one on the Cornell CS website and show it to me before using it

C) Not needed, because I am skipping requirement categories

X) Other (please describe after [Answer]: tag below)

[Answer]: C — Requirement categories are Tier 2, and with Question 1 we are not doing Tier 2 before Dec 16. Record them as deferred, and carry that back to the requirements (FR-ING-06, FR-ELG-02) and user stories (US-06, US-19).
