# Code Generation Plan: U4 Materials and Deadlines, Tier 1

**Design**: `u4-materials-and-deadlines-design-plan.md` (answers Q1 to Q12, decisions D1 to D16), `construction/u4-materials-and-deadlines/` (BR-01 to BR-47)
**Owner**: Sai (MAT). **Deadline**: December 16, 2026
**Branch**: `u4/materials-design`, from `main` (ea90e4a)
**Approval**: Sai, 2026-12-15: "Approve, all A", for this plan, D10 to D16 and Questions 1 to 3 (audit.md)
**Gate**: this is gate 2. Gate 3 is the code review after the last step
**This plan is the single source of truth for U4 code generation.**

## Unit context

| | |
|---|---|
| Stories | US-11, US-12, US-14, US-15, MS-01, MS-03 |
| Depends on | U0 (database, embeddings, model client, tracing, migrations), U1 (`terms.anchor`), U3 (router intents, agent loop, kept schedule). All on `main` |
| Used by | U5: calls `app/service.py` only (rule R1) |
| Tables owned | `documents`, `chunks`, `events`, `event_audit` (created by U0), `anchor_overrides` (new) |
| Layer rules | SQL only in `app/db` (R3). Tools never import agents or the service (R5). Models import only Pydantic and the standard library (R10). Session data never comes from the model (R11) |

## Questions

Please fill in the letter after each `[Answer]:` tag. They can be answered together with the approval of this plan.

## Question 1
The database tests need Postgres with pgvector. This Mac has neither Docker nor Postgres, so the 34 existing database tests are skipped here, and U4's SQL (search, transactions, row locks, audit) could not be checked while it is written. How should they run?

A) Install `postgresql@18` and `pgvector` with Homebrew on this Mac and run the tests against a local throwaway database (Recommended: every step is checked as it is written. The app uses Postgres 16, so a teammate with Docker still runs the tests once on version 16 before the merge)

B) Install nothing. A teammate with Docker runs the database tests on the pushed branch before the code review. SQL errors would then be found late, close to the deadline

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
The bge-small embedding model is not on this Mac. It is needed for a real upload and search; the offline tests use a fake. May it be downloaded once from Hugging Face with the README's command, `uv run python -m app.embeddings`?

A) Yes (Recommended: steps 12 and 13 can then run the demo with real search)

B) No. Real search is checked on a teammate's machine

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
When is the code committed and pushed?

A) One commit per finished step, pushed to this branch once its tests pass. The pull request and the merge into `main` wait for the code review (Recommended: U5 can start on the service functions after step 2, instead of waiting for all of U4)

B) Nothing is committed until the code review is approved, as for U3

C) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Steps

- [x] **Step 1. Dependencies and layer rules.** Add `pymupdf` and `icalendar` to `pyproject.toml` and `uv.lock`. Run `pip-audit`. In `tests/foundation/test_boundaries.py`, allow `pymupdf` only in `app/tools/uploads.py` and `documents.py`, and `icalendar` only in `app/tools/export.py`
- [x] **Step 2. Models, errors, migration and service signatures.** New models in `app/models/materials.py` and `events.py`; `UploadRejected` in `app/errors.py`; `app/db/migrations/0401_materials.sql`. The six service actions exist with their final signatures and answer "isn't available yet", so U5 can start. Tests: JSON round-trips of the new models (PBT-02), the migration
- [x] **Step 3. Dates, DT-1 (US-14).** New `app/tools/dates.py`: wording parser, anchor precedence, week arithmetic, equivalent formats (BR-18, 23, 24, 31, 32). Tests: the demo dates, the override example, and the DT-1 properties (PBT-02, 03)
- [x] **Step 4. Sample syllabus (Q1).** `scripts/make_sample_syllabus.py` writes `tests/fixtures/materials/cs3780-syllabus.pdf` and the test-only MS-01 version (BR-44). Tests: 6 pages, the Late Policy on p. 3, the Schedule on p. 5, no prelim room, "Sample" on every page
- [x] **Step 5. Upload and document pipeline, UP-1 and SV-3 (US-11, MS-03).** New `app/tools/uploads.py` and `documents.py`; `embeddings.count_tokens` (BR-01 to 10, 12). Tests: one per rejection with its message, headings, repeated headers, sections without a heading, stable IDs, the chunking properties (PBT-03)
- [x] **Step 6. Documents repository, ownership and search, T-5 (US-11, US-12, MS-02).** New `app/db/documents_repo.py`; `require_document` and `require_event` in `ownership.py`; `retrieve` in `materials.py` (BR-04, 11, 13 to 16, 38). Tests: one transaction and nothing left after a failure, another session's document is refused and never searched, the fusion properties (PBT-03)
- [x] **Step 7. Citations and the materials agent, CV-1 and AG-4 (US-12, MS-01).** `citations.validate`; the changes to `app/agents/materials.py` (BR-17 to 19, 46, 47). Tests: the US-12 criteria with a scripted model, an invented `[C7]`, a wrong date, a retry that succeeds and one that fails, the injected syllabus, the normalization properties (PBT-03)
- [x] **Step 8. Deadlines, T-6 (US-14, MS-01).** New `app/db/events_repo.py`; `deadlines.extract` (BR-20 to 30, 33). Tests: the three demo rows, wording that is not in the passage is dropped, conflicts between two documents, a confirmed event is never changed, a model failure stores nothing, a second open makes no model call
- [x] **Step 9. Export, T-7 (US-15).** `export.build` (BR-39 to 43). Tests: the US-15 criteria and the required `.ics` round-trip property (NFR-TEST-05(e))
- [x] **Step 10. Service actions (US-11, US-14, US-15).** Fill in `upload_document`, `list_documents`, `open_deadline_review`, `update_event`, `set_anchor_override` and `export_calendar` (BR-34 to 38). Tests: every action end to end, refused edits, one audit record per change, error messages without internal details
- [x] **Step 11. Existing tests.** Update `test_unbuilt_tools_say_so` and the in-memory fakes, and confirm that no U0 to U3 behavior changed
- [x] **Step 12. Live tests with the real models.** New `tests/live/test_live_materials.py`: extraction finds the three demo rows; the late-policy, HW3 and prelim-room questions (demo steps 8 to 10) pass CV-1; the injected syllabus is not obeyed. Each runs three times, because model output varies
- [x] **Step 13. Verify.** All offline and database tests (as answered in Question 1), `ruff`, `mypy`, coverage of at least 80% on the U4 modules, `pip-audit`, deliberate bugs in the new rules to check that the tests catch them, and demo steps 7 to 13 through `app/service.py`
- [x] **Step 14. Documents.** `construction/u4-materials-and-deadlines/code/summary.md` with a "For U5" section (each action, what it returns, its error messages), the README, `aidlc-state.md`, `audit.md`, and the final requirements impact check
- [x] **Step 15. Google Calendar import (Sai, by hand).** Done 2026-12-16: succeeded, reported by the team. Import the exported file and check that HW3 is on Friday, October 2, 2026 at 11:59 PM. The story map requires this before U4 counts as done. The result goes into the code summary, and later into the evaluation report

## Story coverage

| Story | Steps |
|---|---|
| US-11 Upload a syllabus | 2, 4, 5, 6, 10 |
| US-12 Cited answers | 3, 6, 7, 12 |
| US-14 Review deadlines | 2, 3, 8, 10, 12 |
| US-15 Export `.ics` | 9, 10, 15 |
| MS-01 Prompt injection | 4, 7, 8, 12 |
| MS-03 Crafted PDFs | 5, 6, 10 |

Not in this plan: query rewriting (US-13), "What's due this week?" (US-16) and the U4 evaluation suites, all Tier 2, and every screen (U5).

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into the design documents and the table below **before** more code is written, followed by the requirements impact check. If `requirements.md` or `stories.md` would change, Sai is asked first (standing rules 1 and 2).
- Failed or skipped tests are reported as such at the code review.

## Risks

| Risk | Plan |
|---|---|
| `qwen3:8b` misses a deadline or rewords it, so BR-23 drops it | Step 12 measures this on the sample syllabus. If one of the three demo rows is missing, the prompt is changed, never the word-for-word check |
| Little time before December 16, and U5 and Build and Test still follow | Step 2 unblocks U5 early. Steps 3 to 10 are the working product; nothing in them is optional for the demo |
| The real app container is not tested on this Mac (no Docker) | A teammate runs `docker compose up --build` on the branch before the merge |

## Decisions made during generation

| # | Decision | Why | Requirements impact |
|---|---|---|---|
| G1 | `pymupdf` is kept below version 2 (1.28.2 is locked) | Version 2 always installs a layout model and `onnxruntime`, which U4 does not use | None |
| G2 | An answer that cites nothing is valid only if it says the information was not found. "one" in an answer is not checked as a number | The approved BR-17 would have shown "Yes, the exam is open book" as verified without a source | None: FR-MAT-06 and FR-MAT-09 already say this |
| G3 | Table cells on one baseline are joined. Headers are removed only near the page edges. A line with a date is never a heading | A bold "Prelim 1: Thursday of Week 8" would have become a heading, and its deadline would never be found | None |
| G4 | Full-text search joins the words with OR | With AND, "CS 3780 Homework 3" finds nothing unless the passage repeats the course code | None: FR-MAT-04 does not set this |
| G5 | Ambiguous dates and times are not guessed (two dates, "7:30" without AM or PM). A year written in the syllabus wins over the term's | A wrong time in a calendar is worse than an all-day entry the student can edit | None |
| G6 | Names repeated in one document are not compared for conflicts. A confirmed row can be picked. Override changes skip dates the student typed | Weekly quizzes would all conflict. Without the second rule a conflict with a confirmed row could not be settled its way. The third follows Q6: a date the student checked does not change by itself | None |
| G7 | At most 40 chunks per document go to the model | 500 chunks would take most of an hour | None. Listed as a known limit |
| G8 | New module `app/tools/review.py` | The service may not use the database directly (component-dependency.md) | None |
| G9 | `EventEdit` has no separate all-day field | A date without a time already means all-day, and two fields could contradict each other | None |
| G10 | An edited row is compared with the other documents again. A pick also removes a conflicting row whose date now agrees. A confirmed row that another document contradicts needs attention. Audit records also hold `anchor_source`. The computed-date line leaves out the time if the cited passages give several for that day | Without the first two, an edit could hide a conflict or leave a duplicate that cannot be settled. The last avoids attaching one assignment's time to another | None: FR-DL-04, FR-DL-07 and US-14 already ask for conflicts to be shown and changes recorded |
| G11 | The router prompt (`app/router.py`, U3) lists exam dates, rooms and rules under `materials`, and class meeting times under `catalog` | With the real model, "What room is the CS 3780 prelim in?" (demo step 10) went to the catalog on 3 of 3 runs, so the syllabus was never searched. Found in step 12. The U3 owner should look at this change, and the routing evaluation has to be run again after it: the saved report (development cases, 2026-12-13) used the old prompt | None: US-12 already expects this question to be answered from the uploaded materials |
