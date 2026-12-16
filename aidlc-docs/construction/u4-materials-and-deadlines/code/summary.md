# U4 Code Summary (Tier 1)

**Plan**: `construction/plans/u4-materials-and-deadlines-code-generation-plan.md`, with the decisions made on the way (G1 to G11)
**Branch**: `u4/materials-design`

## Where things are

| Part | Code | Stories |
|---|---|---|
| Upload checks (UP-1) | `app/tools/uploads.py` | US-11, MS-03 |
| Document pipeline (SV-3) | `app/tools/documents.py`, `app/db/documents_repo.py` | US-11 |
| Hybrid search (T-5) | `app/tools/materials.py` | US-12 |
| Citation checks (CV-1) | `app/tools/citations.py` | US-12 |
| Dates (DT-1) | `app/tools/dates.py` | US-12, US-14 |
| Finding deadlines (T-6) | `app/tools/deadlines.py`, `app/db/events_repo.py` | US-14, MS-01 |
| Deadline review: edit, confirm, pick, week-one date | `app/tools/review.py` | US-14 |
| Calendar file (T-7) | `app/tools/export.py` | US-15 |
| Ownership checks | `app/tools/ownership.py` | MS-02 |
| Migration | `app/db/migrations/0401_materials.sql` | |
| Sample syllabus | `scripts/make_sample_syllabus.py` writes `tests/fixtures/materials/*.pdf` | demo steps 7 to 14 |

Changed: `app/agents/materials.py`, `app/service.py`, `app/models/events.py`, `app/models/materials.py`, `app/errors.py`, `app/embeddings.py` (`count_tokens`), and two lines of the router prompt in `app/router.py` (U3, see G11).

## For U5

Call only `app/service.py`. Every function raises `UserFacingError`, whose message is safe to show as it is.

| Action | Returns | Notes |
|---|---|---|
| `upload_document(session_id, course_id, filename, data)` | `DocumentMeta` | If `already_uploaded` is true, say "You already uploaded this file for {course}." The course must be in the kept schedule |
| `list_documents(session_id)` | `list[DocumentMeta]`, newest first | Only documents of the courses in the kept schedule |
| `open_deadline_review(session_id, document_id)` | `list[ReviewRow]` | **The first call runs the model, so show a spinner.** Later calls are immediate |
| `update_event(session_id, event_id, edit)` | the `ReviewRow` | Other rows can change too, so load the review again afterwards |
| `set_anchor_override(session_id, course_id, anchor)` | every `ReviewRow` of the course, from all its documents | `anchor` is any date in the student's Week 1 |
| `export_calendar(session_id)` | `IcsFile`, or `NothingToExport` with a `reason` to show | Offer `content` as a download named `filename` |

- `EventEdit(action="edit", interpreted=...)` takes a `datetime` **with a time zone** (`app.tools.dates.NEW_YORK`), or a `date` for an all-day deadline. `EventEdit(action="confirm")` and `EventEdit(action="pick")` take no date.
- `ReviewRow.needs_attention` says which rows to highlight. `source` is the passage to expand. `conflicts_with` lists the event IDs that give another date, which can be in another document.
- In a chat answer, `verified=False` must be shown as unverified. `verified=None` means that the answer is not based on a passage. `calendar_file` holds the file when the student asked for it in chat.

Messages U5 can expect, besides those of the upload checks in BR-02:

| When | Message |
|---|---|
| The model is down or fails | Couldn't find the deadlines right now. Try again. |
| Confirming without a date | Enter a date before confirming. |
| Confirming a conflict | Two documents give different dates. Pick one before confirming. |
| Picking a row without a conflict | This deadline has no conflict to settle. |
| Two tabs changed the same row | This deadline has changed. Reload the review and try again. |
| A week-one date over 120 days from the term's | That date is too far from the start of the term. |
| Another session's ID, or a course that is no longer kept | That document isn't available. / That deadline isn't available. |

## Verification

2026-12-15, on an M3 with 16 GB, Ollama 0.40.22, `qwen3:8b` and `llama3.2:3b`:

| Check | Result |
|---|---|
| Offline and database tests (Postgres 16, pgvector) | 798 passed |
| Live tests with the real models | 47 of 47 passed, 15 of them new (5 checks, 3 runs each) |
| Coverage of the U4 modules | 96% to 100% |
| `ruff`, `mypy` | Clean |
| `pip-audit` | No known vulnerabilities |
| Deliberate bugs | 31 planted, 29 caught. One survivor was a condition that did nothing, now removed. The other was a missing test, now added |
| Demo steps 1 to 13 through `app/service.py`, with real Postgres, models, solver and FA26 data | Every result as in the demo script |
| Routing and session-memory evaluation, development cases, after the router change (G11) | Routing 10 of 10, state matched in 9 of 9 steps (`eval/reports/20261215T163351Z.md`) |

**What the live tests found.** In the first run, "What room is the CS 3780 prelim in?" went to the catalog on 3 of 3 runs. Fixed in the router prompt (G11).

**Time.** Finding the deadlines of the sample syllabus took 9 to 18 s. Chat answers about it took 27 to 53 s, with the late-policy answer slowest (44 to 53 s). That is over the 30 s soft target of NFR-PERF-01, which is reported and not a gate.

**Not checked yet**
- The app container. There is no Docker on this Mac, so a teammate should run `docker compose up --build` on the branch before the merge.
- Checked since: the import into Google Calendar (US-15, plan step 15), done by hand, **succeeded** (reported by the team, 2026-12-16, Build and Test on `388f0db`).

## Known limits

- At most 40 passages of one document are sent to the model when looking for deadlines, those with the most dates first (G7). The trace records how many were left out.
- The citation check proves that each date, time and number is in a cited passage. It cannot tell whether a sentence uses it correctly. That is why every citation can be opened.
- Scanned PDFs are refused.
- A time without AM or PM, such as "7:30", is not guessed. The deadline becomes all-day, and the student can add the time.
- If a student's edit or week-one date makes two documents agree, both rows stay. Confirming both puts the deadline in the calendar twice.
- The `icalendar` library turns the two characters `\N` in any text into a line break. The round-trip test leaves that text out.
- The U4 evaluation suites (citations, deadlines, injection) are Tier 2 and not built. The live tests use one syllabus that the team wrote, so they do not measure accuracy on real syllabi.

## Direct edits of 2026-12-15 (recorded 2026-12-16)

Made outside AI-DLC and recorded afterwards in `construction/plans/direct-edits-2026-12-15-change-plan.md` (DEC-43 to DEC-45, DEC-47). The rules are BR-48 to BR-59 in `functional-design/business-rules.md`.

| Part | Code | Stories |
|---|---|---|
| Migration: optional source, `origin`, `note`, `removed` | `app/db/migrations/0402_student_deadlines.sql` | US-24 |
| Add, remove, restore, the student's own rows | `app/tools/review.py` (`add`, `own_rows`, `remove`, `restore`, `removed`), `app/db/events_repo.py` (`insert`, `removed_for_courses`; `for_courses` leaves out removed rows) | US-24 |
| Student-added events left out of conflicts | `app/tools/deadlines.py` | US-24 |
| Export of a student-added event | `app/tools/export.py` | US-15 |
| Week ahead | `app/tools/workload.py`, `app/models/workload.py` | US-25 |
| Changed models | `app/models/events.py`: `EventStatus.REMOVED`, `Origin`, optional `document_id` and `source_chunk_id`, `note`, `is_students`; `ReviewRow.source` optional | |
| Demo syllabi | `scripts/make_demo_syllabi.py`, `tests/fixtures/materials/demo/` (six PDFs and a README), `tests/materials/test_demo_syllabi.py` | US-24, US-25 |
| Fakes | `tests/fakes/materials.py` | |

New service actions: `add_deadline`, `own_deadlines`, `remove_deadline`, `restore_deadline`, `removed_deadlines`, `week_ahead`.

**Verification:** `0402` was applied without errors to a copy of the `events` table on a local Postgres 16 without pgvector. The full migration chain on the project's Postgres with pgvector is **not checked**. Tests: see the U5 summary.
