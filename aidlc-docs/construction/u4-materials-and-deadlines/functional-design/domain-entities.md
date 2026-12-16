# U4 Domain Entities

**Unit**: U4 Materials and Deadlines, Tier 1
**Plan**: `construction/plans/u4-materials-and-deadlines-design-plan.md` (Questions 1 to 12 answered 2026-12-14)
**Builds on**: the U0 tables `documents`, `chunks`, `events`, `event_audit` (`0002_catalog_and_materials.sql`) and the U0 contract models in `app/models/materials.py` and `app/models/events.py`

## 1. Stored entities

| Entity | Table | Key | Notes |
|---|---|---|---|
| Document | `documents` | `document_id` | One uploaded PDF for one course in one session. The file itself is **not** stored (Q10). New column `deadlines_extracted_at` (BR-20) |
| Chunk | `chunks` | `chunk_id` | A piece of a section: heading, page range, text, 384-dimension embedding, generated full-text vector |
| Event | `events` | `event_id` | A candidate deadline found in one chunk. One source chunk per row (Q5) |
| Event audit | `event_audit` | `id` | Append-only (trigger). One record per change to an event's date, time, all-day flag or status (FR-DL-07) |
| Anchor override | `anchor_overrides` (**new**, migration `0401_materials.sql`) | (`session_id`, `course_id`) | The student's per-course week-one date (Q6) |

### Changes to the schema (migration `0401_materials.sql`)

```sql
ALTER TABLE documents ADD COLUMN deadlines_extracted_at timestamptz;

CREATE TABLE anchor_overrides (
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    course_id  text NOT NULL,
    anchor     date NOT NULL,
    set_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, course_id)
);
```

No other table changes in `0401`. The status list of `events` stays the four statuses of FR-DL-01 (Q5).

### Student-added and removed deadlines (migration `0402_student_deadlines.sql`)

Added 2026-12-16 (direct edits change plan, recorded after the code was written), DEC-45.

```sql
ALTER TABLE events ALTER COLUMN document_id DROP NOT NULL;
ALTER TABLE events ALTER COLUMN source_chunk_id DROP NOT NULL;
ALTER TABLE events ADD COLUMN origin text NOT NULL DEFAULT 'syllabus'
    CHECK (origin IN ('syllabus', 'student'));
ALTER TABLE events ADD COLUMN note text NOT NULL DEFAULT '';
ALTER TABLE events ADD CONSTRAINT syllabus_has_a_source
    CHECK (origin = 'student' OR (document_id IS NOT NULL AND source_chunk_id IS NOT NULL));
ALTER TABLE events DROP CONSTRAINT events_status_check;
ALTER TABLE events ADD CONSTRAINT events_status_check
    CHECK (status IN ('awaiting_review', 'confirmed', 'conflict', 'tbd', 'removed'));
```

A fifth status, `removed`, replaces Q5's four (FR-DL-01, DEC-45). Removed rows are kept, so they can be restored and the audit trail stays whole.

## 2. Identifiers (stable, BR-03)

| ID | Formula | Example |
|---|---|---|
| `document_id` | `doc-` + first 16 hex digits of SHA-256 over `session_id`, `course_id` and the file bytes | `doc-3f9a0c1d2e4b5a69` |
| `chunk_id` | `{document_id}-p{page_start}-{n}`, where `n` counts chunks from 1 within the document | `doc-3f9a...-p5-7` |
| `event_id` | `{document_id}-e{n}`, where `n` counts the kept items in reading order | `doc-3f9a...-e2` |

The same file uploaded again for the same course in the same session gets the same `document_id`, which is how Q7 recognizes it.

## 3. Models (Pydantic, `app/models/`)

Existing contracts are kept. New fields and models are marked **new**.

| Model | Fields | Notes |
|---|---|---|
| `DocumentMeta` **new** | `document_id`, `course_id`, `filename` (≤ 200), `page_count` (1 to 100), `uploaded_at`, `deadlines_extracted: bool`, `already_uploaded: bool = False` | Returned by `upload_document` and `list_documents`. `already_uploaded` is set only on a repeated upload, so the UI can show the BR-04 message (D11) |
| `ValidatedPdf` **new** | `filename`, `data: bytes`, `page_count` | Produced only by UP-1 (`uploads.validate`). SV-3 accepts nothing else |
| `UploadRejected` **new** (exception) | `message` (student-facing), `reason` (for logs) | Subclass of `UserFacingError`, in `app/errors.py`, because `app/models` may import only Pydantic and the standard library (rule R10, D13) |
| `Chunk` | as in U0 | `pages` is `"3"` or `"3-4"`. `text` ≤ 10,000 characters |
| `Passage`, `Citation`, `DraftAnswer`, `CitationCheck` | as in U0 | |
| `ExtractedItem` **new** | `assignment` (1 to 100), `wording` (1 to 200) | One item from the model's structured output (BR-22) |
| `ParsedWording` **new** | `kind: relative \| absolute \| tbd \| unknown`, `week`, `weekday`, `year` (only if written), `month`, `day`, `at` (time) | DT-1 parser result (BR-23) |
| `ResolvedDate` **new** | `value: datetime \| date \| None`, `all_day`, `anchor_source: override \| term_start \| derived \| None` | DT-1 resolver result (BR-24) |
| `CandidateEvent` | as in U0, plus **new** `document_id`. **Since 2026-12-16:** `document_id` and `source_chunk_id` are optional, and new `origin: syllabus \| student`, `note` (≤ 300) and the property `is_students` | `interpreted` is a timezone-aware `datetime` (America/New_York) for timed deadlines, a `date` for all-day ones |
| `ReviewRow` **new** | `event: CandidateEvent`, `source: Citation \| None` (None for a student-added deadline, since 2026-12-16), `needs_attention: bool`, `conflicts_with: list[str]` (event IDs) | What the Deadline review shows (FR-DL-04). `open_deadline_review` and `set_anchor_override` return `list[ReviewRow]` instead of `list[CandidateEvent]` (design change to `component-methods.md`, no requirements impact) |
| `EventEdit` **new** | `action: edit \| confirm \| pick`, `interpreted: datetime \| date \| None` (a date alone means all-day, G9) | `pick` resolves a conflict in favor of this event (BR-34) |
| `EventAudit` **new** | `id`, `event_id`, `at`, `before: dict`, `after: dict` | `before` and `after` hold `interpreted`, `all_day`, `status`, `anchor_source` (G10), and for `pick`, the removed event's source and date |
| `AnchorOverride` **new** | `course_id`, `anchor: date` | |
| `WeekItem` **new, 2026-12-16** | `event_id`, `course_id`, `assignment`, `kind: exam \| project \| homework \| quiz \| other`, `due: date`, `due_text`, `start_by: date` | One deadline of the week ahead (BR-54 to BR-57) |
| `WeekLoad` **new, 2026-12-16** | `start`, `end`, `items: list[WeekItem]`, `weight`, `level: none \| light \| normal \| heavy`, `exams`, `undated` | What `service.week_ahead` returns (FR-DL-09) |
| `IcsFile`, `NothingToExport` | as in U0 | |

All strings have explicit maximum lengths (NFR-SEC-05).

## 4. Relationships

```text
sessions 1---* documents 1---* chunks 1---* events 1---* event_audit
sessions 1---* anchor_overrides            (one per course)
documents.course_id, events.course_id  ->  a course in the session's active schedule
```

Deleting a session deletes everything below it (`ON DELETE CASCADE`). Tier 1 has no action that deletes a document (Q7).

## 5. Event states

```text
                 extraction
                     |
        +------------+-------------+
        |            |             |
        v            v             v
 awaiting_review    tbd         conflict
        |            |             |
        |   edit     | edit with   | pick (this row kept,
        |            | a date      |  the other rows deleted)
        |            v             v
        +------> awaiting_review <-+
                     |
                     | confirm (needs a date)
                     v
                 confirmed
                     |
                     | edit (date or time)
                     v
              awaiting_review
```

Since 2026-12-16 (DEC-45), every state can go to `removed` (the student removes it, with a reason). `restore` takes a removed syllabus row back to `awaiting_review`, or `tbd` with no date, and a student-added row back to `confirmed`. A student-added row starts as `confirmed`.

Text version: extraction creates rows as `awaiting_review`, `tbd` or `conflict`. Editing a `tbd` row with a date, or picking a `conflict` row, makes it `awaiting_review`. Confirming needs a date and makes it `confirmed`. Editing a confirmed row's date or time sends it back to `awaiting_review`. Confirmed rows are never changed by extraction or by a new anchor override (BR-28, BR-37).
