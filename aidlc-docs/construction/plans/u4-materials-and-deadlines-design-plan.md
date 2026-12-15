# Design Plan: U4 Materials and Deadlines, Tier 1

**Stages covered**: Functional Design and NFR Design, as the execution plan runs them for U4 (`unit-of-work.md`, Unit Progress table)
**Requested by**: Sai (MAT owner), 2026-12-14
**Deadline**: December 16, 2026 (final project deadline)
**Gates**: design (this plan), then the code generation plan on a new branch from `main`, then the code review. Every approval is a team decision (`aidlc-state.md`)
**Stories**: US-11, US-12, US-14, US-15, MS-01, MS-03 (Tier 1). US-13 and US-16 are Tier 2 and out of scope here
**Requirements**: FR-MAT-01 to 04 and 06 to 09; FR-DL-01, 02, 04, 06, 07; NFR-SEC-05, 09, 11, 13, 15; NFR-TEST-05(e)
**Session standing rules (Sai, 2026-12-14)**: the same as the team standing rules 1 and 2 in `CLAUDE.md`. Every document update gets a requirements impact check, and design decisions made during code generation are documented before more code is written

## Plan

- [x] Read the U4 scope (`unit-of-work.md`), the story map, US-11, 12, 14, 15, MS-01, MS-03, the demo script (steps 7 to 14), FR-MAT and FR-DL, components UP-1, SV-3, T-5, CV-1, DT-1, T-6, T-7, AG-4, and the U3 hand-off notes ("For teammates")
- [x] Check what is already on `main` (table below)
- [x] Questions to Sai and the team (below), answered 2026-12-14: all A. Q1, Q2, Q12 by the team (group chat), the rest by Sai
- [x] Follow-up questions, if any answer is ambiguous: none needed (no contradictions; see the note on Q4 below)
- [x] Functional Design: `u4-materials-and-deadlines/functional-design/` (`business-logic-model.md`, `business-rules.md`, `domain-entities.md`)
- [x] NFR Design: `u4-materials-and-deadlines/nfr-design/` (`nfr-design-patterns.md`, `logical-components.md`)
- [x] Check the Security Baseline and PBT rules (`nfr-design-patterns.md` sections 5 and 6)
- [x] Requirements impact check on the design (below). Two proposed changes, approved and applied 2026-12-15
- [x] Design approval (gate 1): approved by the team 2026-12-15, including D1 to D9 (D1, D5 and D6 reviewed specifically)

## What is already on `main` (ea90e4a)

| Item | State |
|---|---|
| `documents`, `chunks`, `events`, `event_audit` tables (U0, `0002_catalog_and_materials.sql`) | Built. `event_audit` is append-only (trigger). `events` allows one source chunk per row and the four statuses of FR-DL-01 |
| Per-course week-one override | **No storage.** `terms.anchor` holds the term-wide anchor only (`TERM_START` or derived) |
| `CandidateEvent`, `IcsFile`, `NothingToExport`, `Passage`, `CitationCheck`, `RewrittenQuery` models | Built (contracts) |
| `DocumentMeta`, `EventAudit` models | Not built (U4 adds them) |
| `tools/materials.py: retrieve`, `deadlines.py: extract`, `export.py: build`, `citations.py: validate`, `ownership.py: require_document` | Stubs. They answer `unavailable`, and every document is refused |
| `agents/materials.py` | `MATERIALS_SPEC` exists. `rewrite_query` is Tier 2 and stays a stub |
| Router intents `ask_course_info`, `export_calendar` | Built (U3) |
| Upload validator, document pipeline, date resolver, `documents_repo`, `events_repo`, service actions | Not built |
| `pymupdf`, `icalendar` | Not in `pyproject.toml` yet |
| Demo syllabus | **Not chosen.** No PDF in the repository. The demo script names `cs3780-syllabus.pdf`; the US-11 to US-15 criteria name `cs4780-syllabus.pdf` |

---

## Questions

Please answer each question by filling in the letter after the `[Answer]:` tag. If no option fits, choose the last option (Other) and describe what you want. Options marked **(Recommended)** are my suggestion; you are free to pick any.

### Business logic

## Question 1
Which syllabus does the demo use (demo script steps 7 to 14)? It must contain a Late Policy on p. 3, a Schedule on p. 5 with "HW3 ... due Friday of Week 6 at 11:59 PM", Prelim 1 "Thursday of Week 8, in class", a Final project marked "TBD", and no prelim room.

A) A sample CS 3780 syllabus that we write ourselves, made into a PDF by a script in the repository, clearly marked "Sample syllabus for the CoursePilot demo" on every page. Its text matches the demo script exactly, and the tests use it too (Recommended: we control every page and date, and no course staff document is redistributed)

B) The real FA26 CS 3780 syllabus, supplied by the team as a PDF. The demo script is then rewritten to match its actual text, pages and dates

C) Both: the real syllabus for the live demo and the sample one for the automated tests

D) Other (please describe after [Answer]: tag below)

[Answer]: A - text matches demo script and we control all the information like page, data.

## Question 2
The US-11, 12, 14 and 15 acceptance criteria use `cs4780-syllabus.pdf` for CS 4780, while the demo script (checked against FA26 on 2026-12-13) uses `cs3780-syllabus.pdf` for CS 3780. Should the stories be aligned? Changing `stories.md` needs the team's decision (standing rule 1).

A) Change the acceptance criteria to CS 3780 and `cs3780-syllabus.pdf`, so the tests, the stories and the demo use one example (Recommended)

B) Leave the stories as they are. The criteria are examples, and the tests follow the demo (CS 3780)

C) Other (please describe after [Answer]: tag below)

[Answer]: A - update so that everything aligns with our demo

## Question 3
When are deadlines extracted from a document?

A) The first time the student opens its Deadline review (or the agent calls `extract_deadlines`). The result is stored, and later opens read the stored rows. The upload itself stays fast and never fails because of the model (Recommended)

B) During the upload, right after the chunks are stored. The review table is ready at once, but the upload waits for the model (about 30 to 60 s for a 6-page syllabus on this Mac)

C) Other (please describe after [Answer]: tag below)

[Answer]: A - so when the student opens the deadline review it can get the deadlines, so upload is fast and never fails because of model

## Question 4
How does `extract_deadlines` find the deadlines? T-6 says the model extracts the wording and DT-1 resolves the dates.

A) Python first picks the chunks that contain a date-like phrase (month names, "Week N", weekdays, numeric dates, "TBD"). The agent model (`qwen3:8b`) reads only those chunks and returns the assignment and the **exact** wording. Python keeps an item only if that wording appears word for word in the chunk, then resolves the date with DT-1. Anything that fails the check is dropped (Recommended)

B) Rules only (regular expressions), no model. Faster and fully predictable, but it misses wording the rules don't foresee

C) The model reads the whole document in one call

D) Other (please describe after [Answer]: tag below)

[Answer]: A - Able to get all the dates

## Question 5
How is a `conflict` stored when two documents give different dates for the same assignment (US-14)? The `events` table holds one source chunk per row.

A) One row per source. Rows for the same course and the same assignment (matched after normalizing, so "HW3" = "Homework 3") with different dates are both marked `conflict`. When the student picks one, that row is updated and the other is deleted, and the chosen row's audit record names the other source and its date. No schema or status change (Recommended)

B) Add a `dismissed` status (new 04xx migration) so the losing row is kept. This changes the status list in FR-DL-01, so `requirements.md` changes too

C) Other (please describe after [Answer]: tag below)

[Answer]: A - simple way to resolve conflicts

## Question 6
There is no table yet for the student's per-course week-one override. When the student sets or changes one, what happens to the course's events?

A) A new table `anchor_overrides` (session, course, date), migration 04xx. Events that are not confirmed are resolved again. Confirmed events keep their date and are not touched (Recommended: a date the student checked never changes behind their back)

B) Same table. Confirmed events resolved from the old anchor are also moved and go back to `awaiting_review`

C) Other (please describe after [Answer]: tag below)

[Answer]:  A - a date the student checked never changes behind their back

## Question 7
What happens when the student uploads a document again for the same course?

A) Same content (same file hash): nothing is stored, and the student is told it is already uploaded. Different content: stored as a new document, so both stay and their deadlines can conflict. No deletion in Tier 1 (Recommended: no confirmed deadline is ever lost)

B) A file with the same name replaces the old one. Its chunks and events, confirmed ones included, are deleted

C) Other (please describe after [Answer]: tag below)

[Answer]: A - no data is lost from previous version

## Question 8
Which "equivalent formats" does citation validation accept when it checks that a quoted date, time or number appears in the cited passage (FR-MAT-07)?

A) Dates: month names and their abbreviations, with or without the weekday and the year, and M/D. Times: "11:59 PM", "11:59pm", "23:59". Numbers: digits, "10%", "10 percent", and the words one to ten. Anything else must match exactly (Recommended)

B) Exact text only. Simpler, but more correct answers are marked unverified

C) Other (please describe after [Answer]: tag below)

[Answer]: A - allows for flexibility

### NFR design

## Question 9
Besides the 20 MB size and the PDF signature (FR-MAT-01), should the upload have other limits against crafted PDFs (MS-03)?

A) Yes: at most 100 pages and at most 500 chunks per document, and text extraction stops with "Couldn't read this PDF" after 30 seconds. Everything is checked before anything is stored (Recommended)

B) No: the 20 MB limit is enough for Tier 1

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
Is the uploaded PDF file itself kept?

A) No. Only the extracted chunks and the document's details are stored, and the file is discarded after processing (Recommended: less student data kept, and nothing on disk to clean up)

B) Yes, the file bytes are stored in the database so it can be processed again later

C) Other (please describe after [Answer]: tag below)

[Answer]: A - takes up less storage

## Question 11
An upload must leave no partial records when it fails (MS-03). How is that guaranteed?

A) Everything is computed first (validation, text, chunks, embeddings), then the document and all its chunks are written in **one** database transaction. Any error before or during the write leaves nothing behind (Recommended)

B) Write as it goes, and delete the document (cascading to its chunks) if a later step fails

C) Other (please describe after [Answer]: tag below)

[Answer]: A 

### Process

## Question 12
How should the design be reviewed, given the December 16 deadline?

A) As for U3 Tier 2: after these answers, the functional design and NFR design are reviewed together at one gate, then the code plan, then the code review (Recommended)

B) Approve the design and the code generation plan together at one gate, then the code review

C) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Design decisions beyond the answers

These were needed to write the design and are open for review at this gate.

| # | Decision | Where |
|---|---|---|
| D1 | The model never computes dates in answers. Python appends the computed date for a quoted relative wording (DEC-24) | BR-19 |
| D2 | `documents.deadlines_extracted_at` marks a finished extraction, so a document with no deadlines is not sent to the model again | BR-20, migration 0401 |
| D3 | `document_id` is a hash of session, course and file bytes, which is how a repeated upload is recognized (Q7) without a new column | BR-03, BR-04 |
| D4 | "Week N" with no weekday, and week numbers outside 1 to 20, give `tbd` rows instead of a guessed day | BR-24, BR-32 |
| D5 | A new conflicting date never demotes a `confirmed` event: only the new row is `conflict` | BR-27 |
| D6 | Editing a confirmed event's date or time sends it back to `awaiting_review`; confirming a `conflict` row is refused until one is picked | BR-34 |
| D7 | An override must be within 120 days of the term anchor | BR-37 |
| D8 | The Deadline review returns `ReviewRow` (event, source passage, needs-attention flag, conflicting rows). `component-methods.md` updated to match | `domain-entities.md` section 3 |
| D9 | Chunk tokens are counted with the bge-small tokenizer, so every chunk fits the embedding model's 512-token window | BR-08 |

**Added on 2026-12-15 while planning the code (gate 2). Approved together with the code generation plan:**

| # | Decision | Why | Where |
|---|---|---|---|
| D10 | The 500-token limit counts the heading too | The heading is embedded with the text. Without this, a full chunk could pass the model's 512-token limit and lose its end, which D9 promised would not happen | BR-08 |
| D11 | `DocumentMeta.already_uploaded` | The UI needs to know that a repeated upload stored nothing (Q7) | `domain-entities.md` |
| D12 | The agent is given the list of uploaded documents, and a service action `list_documents` is added | `extract_deadlines` needs a `document_id`, and nothing told the model or the UI which ones exist | BR-46, `component-methods.md` |
| D13 | `UploadRejected` lives in `app/errors.py` | Rule R10 keeps `app/models` free of other app modules | `domain-entities.md` |
| D14 | `extract_deadlines` gets the request's trace through a wrapper in the materials agent | Its model call must be traced, and tools receive no trace. The U3 loop does not change | `logical-components.md` |
| D15 | `embeddings.count_tokens` | Only `app/embeddings.py` may load the embedding model | `logical-components.md` |
| D16 | Python writes the reply when the agent lists extracted deadlines | The model's version would hold dates with no passage to cite, so CV-1 would mark every such answer unverified | BR-47 |

Requirements impact of D10 to D16: none. Each one implements FR-MAT-02, FR-MAT-07, FR-DL-01, US-11 and US-14 as written.

**Note on Q4**: option A keeps only deadlines whose exact wording is found in the passage. It favors correct dates over finding every date: a deadline the model words differently from the syllabus is dropped, not guessed.

## Requirements impact check (2026-12-14)

| Change | Impact | Action |
|---|---|---|
| Stories US-11, 12, 14, 15 use CS 3780 and `cs3780-syllabus.pdf`; demo script note | `stories.md` | Done, as the team decided (Q1, Q2) |
| Upload limits: 100 pages, 500 chunks, 30 s, encrypted PDFs refused (Q9, BR-01) | FR-MAT-01 states only the 20 MB limit and the signature check. MS-03 has no criterion for these limits | **Proposed change 1**, approved 2026-12-15 and applied to FR-MAT-01 and MS-03 |
| Same file uploaded again is recognized and not stored twice; a changed file is kept as a new document (Q7, BR-04) | US-11 has no criterion for re-uploads | **Proposed change 2**, approved 2026-12-15 and applied to US-11 |
| D1 to D9, the no-file-kept rule (Q10), one-transaction writes (Q11) | Consistent with FR-MAT, FR-DL, DEC-24, NFR-PRIV-02 and MS-03 as written | None |
| FR-MAT-05 and US-13 (Tier 2) still use CS 4780 as an example | Outside the team's Q2 decision (US-11, 12, 14, 15) | Left on CS 4780: Tier 2, out of scope (Sai, 2026-12-15) |
