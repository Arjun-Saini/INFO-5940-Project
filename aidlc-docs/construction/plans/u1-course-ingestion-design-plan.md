# Design Plan: U1 Course Ingestion, Tier 1

**Stages covered by this gate**: Functional Design, NFR Design
**Stories**: US-17, US-18, and the course-description part of MS-01
**Requirements**: FR-ING-01, 02, 03, 04, 07, 09, 10, 11, 13, 14 (FR-ING-08 is the eligibility check, built in U2)
**Run with**: `SUBJECTS=CS`

## Plan

- [x] Profile the real FA26 CS catalog
- [x] Prototype the structure check and both model prompts on the real text
- [x] Functional Design: `functional-design/`
- [x] NFR Design: `nfr-design/`
- [x] Check Security Baseline and PBT rules
- [x] Check the impact on requirements and user stories: Questions 7 to 10 in `requirements-impact-questions.md`
- [x] Team answers to Questions 7 to 10: all A (2026-12-13)
- [x] Team approval (2026-12-13)
- [x] Carry decisions 1 and 2 into `component-methods.md`, and the answers to Questions 7 to 10 into the affected documents

## What the prototype showed (2026-12-13, `qwen3:8b`)

| Measure | Result |
|---|---|
| CS courses | 86: 50 with prerequisite text, 36 with none. The one course with separate corequisite text (CS 3110) also has prerequisite text |
| Texts Python can parse without doubt | 19 of 50. The other 31 say things a rule cannot hold, such as "background equivalent to", or are ambiguous |
| Model rule matches Python's, first prompt | 7 of 19 |
| Same, after clearer instructions with invented examples | 16 of 19 |
| The 3 misses (CS 2800, CS 3780, CS 4750) | Wrong trees that the model scored 0.97. Only check (f) catches them |
| Topic tags for levels 1000 to 4000 | `ml` on CS 3780, 4701, 4744, 4787 and 4789 |
| Time | About 3 s per prerequisite text and 2 s per course for tags, so about 5 minutes for a full run |

The prompt was adjusted using these 19 texts, so 16 of 19 is not an independent accuracy figure. The evaluation suite (Tier 2) measures that.

**What this means for students**: about 16 courses can give `met` or `unmet`, courses with no prerequisites give `met`, and about 34 give `needs_confirmation` with the catalog's wording. CS 2800, CS 3110, CS 3780 and CS 4820 are in the last group.

## Question categories considered

| Category | Result |
|---|---|
| Business logic, rules, domain model | Fixed by FR-ING and DEC-26 to DEC-31. Remaining choices are below |
| Data flow, integration | Class Roster API profiled. Questions 7 to 9 cover catalog fields the requirements do not mention |
| Error handling, resilience | Designed in `nfr-design/`. NFR-SEC-15 fixes the direction: fail closed |
| Scalability, performance | N/A: one offline batch run per term (NFR-PERF-02) |
| Security | Security Baseline, MC-04, MC-05, MS-01 |
| Frontend | N/A: no UI in this unit |

## Decisions to review

| # | Decision | Why |
|---|---|---|
| 1 | One file per term holds the derived records: `data/derived/FA26.json`, listed by course. It is also the cache | Easy to review in a pull request. The seed finds a record by course, so it works whatever `AGENT_MODEL` is set to. Replaces `cache.get` and `cache.put` in `component-methods.md` |
| 2 | Trust is never stored in the file. The seed runs the whole gate on every load | An edited file cannot mark a rule as trusted (MC-04). Changing the threshold needs no new model calls |
| 3 | The structure parser accepts only course codes, "and", "or", commas, semicolons and "or equivalent(s)". Any other word makes the rule uncertain | New wording fails safe without anyone extending a list |
| 4 | The prompt version includes a hash of the prompt | Editing a prompt always invalidates the old results |
| 5 | Rules that fail the gate are not retried with hints | The gate should judge the model's own answer. The cost is a few more `needs_confirmation` results |
| 6 | A run stops without saving if more than 10% of courses fail validation | A changed API should not quietly replace a good export with a partial one |
| 7 | Ingestion writes files only. The database is loaded when the app starts | The database port is not published, so a command on the host cannot reach it |
