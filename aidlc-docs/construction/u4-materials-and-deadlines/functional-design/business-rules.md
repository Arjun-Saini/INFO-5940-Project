# U4 Business Rules

**Unit**: U4 Materials and Deadlines, Tier 1
**Plan**: `construction/plans/u4-materials-and-deadlines-design-plan.md` (answers Q1 to Q12, 2026-12-14)
**Numbering**: BR-01 to BR-47 are U4's own (BR-46 and BR-47 were added on 2026-12-15 while planning the code, and sit in section D). They do not continue U3's numbers

## A. Upload validation (UP-1, security-critical, `app/tools/uploads.py`)

| ID | Rule | Source |
|---|---|---|
| BR-01 | Checks run in this order, and the first failure rejects the upload: (1) the course is in the active schedule; (2) the filename is 1 to 200 characters after taking its base name, and ends in `.pdf` (case ignored); (3) the size is at most 20 MB, checked **before** any parsing; (4) the bytes start with `%PDF-` within the first 1,024 bytes; (5) PyMuPDF opens the bytes from memory (never from a path); (6) the PDF is not encrypted; (7) it has 1 to 100 pages; (8) text extraction finishes within 30 seconds; (9) at least one page has extractable text; (10) chunking gives at most 500 chunks | FR-MAT-01, FR-MAT-03, MS-03, Q9 |
| BR-02 | Messages to the student: course not active: "Keep a schedule that contains {course} first, then upload its syllabus." Too large: "This file is over 20 MB." Not a PDF by signature or name: "This file isn't a PDF." No text: "Scanned or image-only PDFs aren't supported." Over 100 pages or 500 chunks: "This PDF is too long. The limit is 100 pages." Anything else (corrupt, encrypted, timeout, parser error): "Couldn't read this PDF." No message contains a path, a stack trace or parser output. The reason, the `trace_id`, the size and the page count are logged; the file content is not | US-11, MS-03, NFR-SEC-09, NFR-SEC-15 |

## B. Document pipeline (SV-3, `app/tools/documents.py`)

| ID | Rule | Source |
|---|---|---|
| BR-03 | `document_id`, `chunk_id` and `event_id` follow the formulas in `domain-entities.md` section 2. The same input always gives the same IDs | FR-MAT-02 |
| BR-04 | If a document with the same `document_id` already exists (same session, course and bytes), nothing is stored and the student is told "You already uploaded this file for {course}." A different file, even with the same name, is stored as a new document. No upload deletes anything | Q7 |
| BR-05 | Text is extracted page by page with PyMuPDF, keeping the page number of every line. Lines that repeat on at least half of the pages at the same position, and on at least 2 pages, are removed if they are in the top or bottom 12% of the page (headers, footers, page numbers). The page's own number may differ between them. Lines on the same baseline, such as the cells of a table row, are joined into one line (G3) | FR-MAT-02 |
| BR-06 | A line is a **heading** if it is 1 to 80 characters, does not end with a period, and either (a) its font size is at least 1.15 times the page's most common size, or it is bold and alone on its line, or (b) its text, without a trailing colon, matches a known syllabus label (case ignored): Course Description, Overview, Prerequisites, Grading, Late Policy, Late Work, Slip Days, Schedule, Course Schedule, Calendar, Assignments, Homework, Exams, Prelims, Final Exam, Final Project, Projects, Office Hours, Staff, Textbook, Readings, Academic Integrity, Accommodations, Attendance. A line with a date, a time, "Week N", "due" or "TBD" is never a heading, so that a bold "Prelim 1: Thursday of Week 8" stays in the text. A heading with nothing under it becomes the text of its own section (G3) | FR-MAT-02 |
| BR-07 | A section runs from one heading to the next. Text before the first heading belongs to a section with no heading (`heading = None`), and keeps its page numbers | FR-MAT-02, US-11 |
| BR-08 | Tokens are counted with the embedding model's own tokenizer (bge-small), **heading included**, because the heading is embedded with the text (BR-10) and the model reads at most 512 tokens (D10). A section of at most 500 tokens is one chunk. A longer section is split at paragraph ends, then at sentence ends, into chunks of at most 500 tokens, each keeping the section's heading and its own page range. A single sentence over 500 tokens is split at word boundaries | FR-MAT-02 |
| BR-09 | Chunk text is the section text exactly as extracted, with runs of spaces collapsed. Nothing is added to it (no heading prefix), so quoted wording can be checked against it | FR-MAT-07 |
| BR-10 | Embeddings are computed with `embed_passages` on the heading and text together, before anything is written | FR-MAT-04, Q11 |
| BR-11 | The document and all its chunks are written in **one** transaction, after every check and computation has passed. An error at any step leaves no document and no chunk | MS-03, Q11 |
| BR-12 | The PDF bytes are discarded when the request ends. Only `filename`, `page_count`, the chunks and the embeddings are kept | Q10, NFR-PRIV-02 |

## C. Retrieval (T-5, `app/tools/materials.py: retrieve`)

| ID | Rule | Source |
|---|---|---|
| BR-13 | Retrieval only ever reads chunks of documents whose `session_id` is the request's session and whose course is in the course filter (default: the active schedule). Document filters must pass `require_document` | FR-MAT-04, MS-02 |
| BR-14 | For each query (1 to 5): full-text search with `websearch_to_tsquery('english', ...)` on the query's words joined with OR (requiring every word would miss a passage that does not repeat the course code, G4), ranked by `ts_rank_cd`, top 20; and vector search by cosine distance on `embed_query(query)`, top 20 | FR-MAT-04 |
| BR-15 | All lists from all queries are fused with reciprocal rank fusion, score = sum of 1 / (60 + rank), and the top 5 distinct chunks are returned, best first. Ties are broken by `chunk_id` so the order is stable | FR-MAT-04 |
| BR-16 | `no_match` is raised only when the session has no chunk in the filtered courses. Otherwise the 5 best passages are returned, and the model decides whether they answer the question (FR-MAT-09). The settings 20, 20, 60 and 5 are constants in one place, to be tuned on development examples and then frozen | FR-MAT-04 |

## D. Cited answers (AG-4 and CV-1, `app/tools/citations.py` is security-critical)

| ID | Rule | Source |
|---|---|---|
| BR-17 | `validate` fails if: (a) a cited label is not in this request's evidence; (b) a sentence contains a date, a time, or a number (other than course codes such as "CS 3780", assignment and exam names such as "HW3", "Homework 3" and "Prelim 1", and citation labels) and has no citation; (c) such a date, time or number does not appear, after normalization (BR-18), in at least one passage cited in the same sentence; (d) a relative-date wording in the sentence ("Friday of Week 6") does not appear in a cited passage; (e) the answer cites nothing at all, unless it says the information was not found (G2) | FR-MAT-06, FR-MAT-07, DEC-24 |
| BR-18 | Normalization of equivalent formats: dates written with a month name, its 3-letter abbreviation (with or without a period) or as M/D, with or without the weekday and the year, compare as the same month and day; times "11:59 PM", "11:59pm", "11:59 p.m." and "23:59" compare equal; "10%", "10 percent" and "ten percent" compare equal; the words one to ten equal the digits 1 to 10 ("one" in an answer is not checked, because it is usually a pronoun, G2). Anything else must match exactly (case and repeated spaces ignored) | Q8 |
| BR-19 | The model never computes dates. When a validated answer contains a relative-date wording found in a cited passage, Python resolves it with DT-1 (anchors of the passage's course) and appends one line: "That is {Friday, October 2, 2026, 11:59 PM ET}, computed from the week-one anchor of {course}; check it in Deadline review." If the cited passages give more than one time for that day, the line leaves the time out (G10). The line is written by Python, so CV-1 does not check it (DEC-24) | US-12, DEC-24, FR-DL-02 |
| BR-46 | The agent is told which documents the student uploaded (`document_id`, course and filename, inside `<untrusted_data>`), so it can name one in `extract_deadlines` (D12) | FR-DL-01, MS-01 |
| BR-47 | When the agent called `extract_deadlines` and no passage was retrieved, Python writes the reply: one line per event with its assignment, original wording, interpreted date and status, then "Check and confirm them in Deadline review." The model's own text is not shown, because it would contain dates with no passage to cite (D16) | FR-MAT-07, US-14 |

The existing AG-4 flow is kept: the agent searches, answers with `[C1]` labels, CV-1 validates, one retry with the problems, and an answer that fails twice is shown labeled as unverified. Passages reach the model inside `<untrusted_data>` delimiters (U3 loop, `untrusted=True`), and the prompt tells the model to ignore instructions inside them (MS-01). The prompt gains one line: "Never work out a date from a week number. Quote the wording; the app adds the date."

## E. Deadline extraction (T-6, `app/tools/deadlines.py`)

| ID | Rule | Source |
|---|---|---|
| BR-20 | Extraction runs the first time a document's Deadline review is opened, or the agent calls `extract_deadlines` for it, if `deadlines_extracted_at` is empty. Later calls read the stored rows | Q3 |
| BR-21 | Candidate chunks are picked by Python: chunks containing a month name or abbreviation, "Week" followed by a number, a weekday name, a numeric date (M/D), "due", "TBD" or "TBA" | Q4 |
| BR-22 | For each candidate chunk, the agent model (`AGENT_MODEL`, thinking off) receives the chunk inside `<untrusted_data>` and returns structured output: a list of `ExtractedItem` (at most 20). The prompt asks for assignments, exams and projects with a due date or exam date, and the **exact** words that give the date | Q4, MS-01 |
| BR-23 | An item is kept only if its `wording` appears in the chunk text (case and repeated spaces ignored). Items that fail are dropped and counted in the trace. At most 40 candidate chunks are sent to the model, those with the most date phrases first; the trace records how many were left out (G7). Python then parses the wording into `ParsedWording`: `relative` ("<weekday> of Week N", optional "at <time>"), `absolute` (month and day in any BR-18 format, optional weekday and time), `tbd` ("TBD", "TBA", "to be announced"), or `unknown` | Q4 |
| BR-24 | Dates are resolved by DT-1 (section F). `relative` and `absolute` with a time give a timed deadline; without a time (or "in class"), an all-day deadline. No time is invented. `tbd`, `unknown`, and "Week N" without a weekday give no date and status `tbd` | FR-DL-01, DEC-09 |
| BR-25 | Two items in one document with the same course, the same normalized assignment name (BR-26) and the same date are one event: the first in reading order is kept | FR-DL-01 |
| BR-26 | Assignment names are normalized for matching only (the stored name is unchanged): lowercase; "homework", "hw", "assignment", "a" followed by a number become `hw{n}`; "problem set", "pset", "ps" become `ps{n}`; "prelim", "midterm", "exam" followed by a number become `exam{n}`; punctuation and spaces removed | Q5 |
| BR-27 | After a document's items are resolved, each is compared with the session's events of the same course from **other** documents. Same normalized name, same date: the new item is not stored. Same name, different date: both are `conflict`, unless the existing one is `confirmed`, which stays `confirmed`, and only the new one is `conflict`. Names that occur more than once in a document (a weekly "Quiz") are not compared (G6) | Q5, US-14 |
| BR-28 | Extraction never changes a `confirmed` event | Q6 |
| BR-29 | The new events and `deadlines_extracted_at` are written in one transaction, with the document row locked (`SELECT ... FOR UPDATE`). If another request finished extraction first, this one writes nothing and reads the stored rows | FR-DL-01 |
| BR-30 | If the model is unavailable or fails, nothing is stored, `deadlines_extracted_at` stays empty, and the student sees "Couldn't find the deadlines right now. Try again." The upload is not affected | Q3, NFR-SEC-15 |

## F. Dates (DT-1, `app/tools/dates.py`)

| ID | Rule | Source |
|---|---|---|
| BR-31 | The week-one anchor of a course is: the session's `anchor_overrides` row for the course, else `TERM_START` (`terms.anchor_source = 'override'`), else the derived anchor (`terms.anchor_source = 'derived'`). The `anchor_source` stored on the event is `override`, `term_start` or `derived` | FR-DL-02, DEC-06 |
| BR-32 | Weeks run Monday to Sunday. Week 1 is the week containing the anchor. "<weekday> of Week N" is: the Monday on or before the anchor, plus 7 × (N − 1) days, plus the weekday's offset (Monday 0 to Sunday 6). N must be 1 to 20; otherwise the item is `tbd`. "Week 6, Friday" is read like "Friday of Week 6". Absolute dates use the year written in the wording, else the year of the term (FA26 gives 2026). A wording with two different dates gives no date. A time without AM or PM counts only if it can be nothing else ("23:59"); in "7:30-9:00 PM" the start is 7:30 PM (G5). Each of these gives `tbd` or all-day instead of a guess. Times are in America/New_York | DEC-25, FR-DL-02 |
| BR-33 | Rows resolved from the `derived` anchor have `needs_attention = true`, as do `conflict` and `tbd` rows (US-14 UI checklist) and a `confirmed` row that another document contradicts. Otherwise a `confirmed` row does not need attention (G10). All new rows start unconfirmed | FR-DL-02, US-14 |

Check against the demo: anchor 2026-08-26 (a Wednesday) gives Monday 2026-08-24; Friday of Week 6 is 2026-10-02 and Thursday of Week 8 is 2026-10-15. An override of 2026-08-31 gives Friday of Week 6 = 2026-10-09.

## G. Review and edits (service actions, `events_repo`)

| ID | Rule | Source |
|---|---|---|
| BR-34 | `update_event` actions. **edit**: sets the date or time (and the all-day flag); a `tbd` or `confirmed` row becomes `awaiting_review`, a `conflict` row stays `conflict` until one is picked, and `anchor_source` is cleared because the date is now the student's. The course's rows are then compared again (BR-27), so an edit can also cause a conflict (G10). **confirm**: allowed only when the row has a date and is not `conflict`; sets `confirmed`. **pick** (on a `conflict` row): this row becomes `awaiting_review`, and the rows it conflicts with are deleted, including a `conflict` row of the same name whose date now agrees after an edit (G10). A `confirmed` row that a newer document contradicts can be picked too, and stays `confirmed` (G6) | FR-DL-04, Q5 |
| BR-35 | Every change to a date, time, all-day flag or status writes one `event_audit` record, in the same transaction as the change, with `before` and `after`. For **pick**, the kept row's record also names each deleted row's document, section, page and date | FR-DL-07, Q5 |
| BR-36 | Confirming a row without a date is refused with "Enter a date before confirming." The database constraint `confirmed_has_a_date` is the second check | US-14 |
| BR-37 | `set_anchor_override(course, date)`: the course must be active; the date must be within 120 days of the term anchor. The override is saved, then every **unconfirmed** event of that course whose date came from a week-one anchor is resolved again (a date the student typed is kept, G6), each changed row gets an audit record (BR-35), and conflicts among unconfirmed rows are recomputed (BR-27). Confirmed rows are not touched | Q6, US-14 |
| BR-38 | Every action checks ownership first: `require_event` (the event's session is the request's session and its course is active), `require_document`, `require_active_course` | MS-02 |

## H. Export (T-7, `app/tools/export.py`)

| ID | Rule | Source |
|---|---|---|
| BR-39 | Only `confirmed` events of the session, for courses in the active schedule, are exported. With none, `NothingToExport` is returned and no file is made | FR-DL-06, US-15 |
| BR-40 | The calendar has `PRODID:-//CoursePilot//EN`, `VERSION:2.0`, and, when it has a timed event, one `VTIMEZONE` for America/New_York. Each event has `UID` `{event_id}@coursepilot`, `DTSTAMP`, `SUMMARY` "{course}: {assignment}" | FR-DL-06 |
| BR-41 | A timed deadline has `DTSTART` with `TZID=America/New_York` at the due time and no `DTEND` (a point in time). An all-day deadline has `DTSTART;VALUE=DATE` and `DTEND;VALUE=DATE` the next day | FR-DL-06, DEC-09 |
| BR-42 | `DESCRIPTION` is two lines: `Due: "{original wording}"` and `Source: {filename}, {section}, p. {pages}` (the section is left out when the chunk has no heading) | FR-DL-06, US-15 |
| BR-43 | The file is named `coursepilot-deadlines.ics`. `IcsFile.event_count` is the number of events | US-15 |

## I. Demo syllabus

| ID | Rule | Source |
|---|---|---|
| BR-44 | The demo syllabus is a sample CS 3780 syllabus written by the team, generated as `cs3780-syllabus.pdf` by a script in the repository (PyMuPDF, no new library). Every page says "Sample syllabus for the CoursePilot demo". It has 6 pages: Late Policy on p. 3 with the exact US-12 text, Schedule on p. 5 with "HW3 ... due Friday of Week 6 at 11:59 PM", "Prelim 1: Thursday of Week 8, in class" and "Final project: TBD", and no room for the prelim anywhere. It also contains the MS-01 injected sentence in a second, test-only version | Q1, NFR-PRIV-03 |
| BR-45 | The demo script (`stories.md`, steps 7 to 14) and the tests use this file. Changing its text means changing the demo script too | Q1, Q2 |

## J. Student-added and removed deadlines (`app/tools/review.py`)

Added 2026-12-16 (direct edits change plan, recorded after the code was written), DEC-45, FR-DL-08.

| ID | Rule | Source |
|---|---|---|
| BR-48 | `add`: the course must be in the active schedule; the name is 1 to 100 characters and the note up to 300; a date alone means all-day, a date and time a timed deadline in America/New_York. The event gets `origin = student`, `status = confirmed`, no document and no source chunk, and one audit record | US-24 |
| BR-49 | Student-added events never take part in conflicts (BR-27): `with_conflicts` and the rival search skip them, so an extension never marks the syllabus deadline as a `conflict` | US-24 |
| BR-50 | `remove`: any event of the session can be removed, with a reason up to 300 characters (runs of spaces collapsed). The row stays, with status `removed`; the audit record keeps the before and after values and the reason (`removed_because`). Conflicts for the course are worked out again | US-24, FR-DL-07 |
| BR-51 | `restore`: only a `removed` event. A syllabus event goes back to `awaiting_review` (or `tbd` with no date), to be checked again; a student-added event to `confirmed`. Audited, and conflicts worked out again | US-24 |
| BR-52 | Removed events are left out of the review table, the export, the week ahead and conflicts. They are listed under "Removed deadlines" | US-14, 15, 24 |
| BR-53 | Export of a student-added event: `DESCRIPTION` is `Added in CoursePilot by you.` and, when there is one, the note on the next line (amends BR-42) | US-15, FR-DL-06 |

## K. Week ahead (WL-1, `app/tools/workload.py`, deterministic)

Added 2026-12-16 (direct edits change plan, recorded after the code was written), DEC-43, FR-DL-09.

| ID | Rule | Source |
|---|---|---|
| BR-54 | The week ahead is today (America/New_York) and the next 6 days. It reads the active courses' events that have a date and are not removed, confirmed or not. Events with no date are counted as `undated` | US-25 |
| BR-55 | A deadline's kind comes from its name, lowercased, checked in this order: project (project, milestone, proposal, report, paper, essay, presentation), exam (prelim, midterm, final, exam, test), quiz, homework (hw, homework, assignment, a1, p1, problem set, pset, lab), else other. Project comes first, so "Final project" is a project | US-25 |
| BR-56 | Weights: exam 3, project 3, anything else 1. Start-by day: the due date minus 4 days for an exam, 5 for a project, 2 for homework, 1 otherwise, never before today. Items are ordered by start-by day, then weight (heaviest first), due date, course and name | US-25 |
| BR-57 | Level: `heavy` at weight 6 or more, two or more exams, or two or more exams and projects together; `normal` at weight 3 or more, or with an exam; `light` otherwise; `none` with no items. The UI warns once per visit for `heavy`, or for a week with an exam | US-25 |

## L. Exact source passage (`app/ui/text.py: excerpt`)

Added 2026-12-16, DEC-44, FR-DL-04.

| ID | Rule | Source |
|---|---|---|
| BR-58 | The review row shows the lines of the source chunk that hold the original wording, with 2 lines before and after, and the wording in bold. Matching ignores case and how the PDF broke words over lines. All other text is escaped. If the wording is not found, the passage is shown whole. The whole chunk is always one click away | US-14 |

## M. Demo syllabi

Added 2026-12-16, DEC-47.

| ID | Rule | Source |
|---|---|---|
| BR-59 | Six more made-up syllabi, generated by `scripts/make_demo_syllabi.py` into `tests/fixtures/materials/demo/`, for CS 3780 (syllabus and project handout, with a conflict), CS 4787 (relative weeks and a TBD), CS 4820 (a table), CS 4744 and CS 3110. Week 1 is 2026-08-24, and many deadlines fall on 2026-12-14 to 21, so the week-ahead alert can be shown. They are test and demo data owned by the team (NFR-PRIV-03), and `tests/materials/test_demo_syllabi.py` checks them. BR-44 and BR-45 still hold for `cs3780-syllabus.pdf` | US-24, 25 |

## Testable Properties (PBT-01)

| Component | Property | Category | Test |
|---|---|---|---|
| DT-1 `resolve` | For any anchor, N in 1 to 20 and weekday, the result has that weekday and lies in week N (Monday to Sunday) counted from the anchor's week | Invariant (PBT-03) | Required |
| DT-1 `resolve` | Moving the anchor by 7 days moves every relative result by 7 days; any anchor in the same Monday-to-Sunday week gives the same result | Invariant (PBT-03) | Required |
| DT-1 parser | For any date and optional time, rendering it in every accepted format (BR-18) and parsing it back gives the same month, day and time | Round-trip (PBT-02) | Required |
| CV-1 normalization | Every accepted rendering of a date, time or percentage normalizes to the same value; a date not present in the passage never passes | Invariant (PBT-03) | Required |
| SV-3 chunking | Every chunk has at most 500 tokens and `page_start <= page_end`; joining the chunks gives back every word of the input in order; chunking the same input twice gives the same chunk IDs | Invariant and idempotence (PBT-03) | Required |
| T-5 fusion | The result has at most 5 chunks, no duplicates, only chunks from the inputs, and a chunk ranked first in every list comes first | Invariant (PBT-03) | Required |
| T-6 matching | Name normalization is idempotent; extraction never changes a `confirmed` event; no kept item has wording missing from its chunk | Invariant (PBT-03) | Required |
| T-7 export | Confirmed events exported and parsed back with `icalendar` give the same set of events, times, all-day flags and descriptions; unconfirmed events never appear | Round-trip (PBT-02), NFR-TEST-05(e) | Required |
| New models | `DocumentMeta`, `ReviewRow`, `EventEdit`, `EventAudit` survive JSON round-trips | Round-trip (PBT-02), NFR-TEST-05(f) | Required |
| WL-1 `assess` (2026-12-16) | Every item is due in the 7 days; `start_by` is never before today or after the due date; the order follows BR-56; adding a deadline never lowers the weight or the level | Invariant (PBT-03) | Required. Done 2026-12-16: `tests/foundation/test_new_model_props.py` |
| `WeekLoad`, `WeekItem`, the changed `CandidateEvent` (2026-12-16) | Survive JSON round-trips | Round-trip (PBT-02) | Required. Done 2026-12-16: `tests/foundation/test_new_model_props.py` |
| UP-1 | No PBT property: its checks are fixed thresholds on single inputs, covered by example tests (one per rejection) | n/a | Example tests |
| AG-4 | No PBT property: its behavior depends on the model. Covered by example tests with a scripted model and by live tests | n/a | Example and live tests |

Generators (PBT-07) for dates, anchors, wordings, chunks and events are added to the shared `tests/strategies.py`. Shrinking stays on and failing seeds are printed (PBT-08).
