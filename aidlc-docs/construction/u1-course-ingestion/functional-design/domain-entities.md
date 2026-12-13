# U1 Domain Entities

Existing models are reused: `Course`, `Section`, `Meeting`, `TopicTag`, `PrereqRule`, `PrereqRecord`, `DerivedRecordEnvelope`, `TermInfo`.

## New entities (private to `app/ingest`)

| Entity | Fields | Notes |
|---|---|---|
| `CatalogCourse` | `course_id`, `title`, `description`, `cross_listings`, `credits_min`, `credits_max`, `prereq_text?`, `coreq_text?`, `sections`, `enrollment_note`, `forbidden_overlaps` | What any source adapter returns. Same limits as `Course` |
| `CatalogExport` | `term`, `source`, `fetched_at`, `courses`, `skipped` (course and reason) | Saved as `data/catalog/<term>.json` |
| `DraftRule` | `op`, `course?`, `children` | The model's answer, before the strict `PrereqRule` checks. A group of one is replaced by its child |
| `RuleDraft` | `source_text`, `rule?`, `score?` | The saved payload for a rule. Both are empty if the model gave no valid rule |
| `TagDraft` | `source_text`, `tags` (tag, score, justification) | The saved payload for tags |
| `CourseDerivations` | `prereq?`, `tags?`, each a `DerivedRecordEnvelope` | One per course |
| `DerivedFile` | `term`, `courses` (course ID to `CourseDerivations`) | Saved as `data/derived/<term>.json` |
| `GateResult` | `failed_checks`, `trusted` | Output of the gate |
| `IngestReport`, `SeedReport` | Counts | Logged at the end |

## Changes to shared models and tables

For DEC-34 and DEC-35. Both are additions with defaults, so nothing breaks in other units.

| Where | Change |
|---|---|
| `Course` | `enrollment_note: str = ""` (up to 1000 characters) and `forbidden_overlaps: list[CourseId] = []` (up to 30) |
| Migration `0101_catalog_notes.sql` | The same two columns on `courses` |

## New settings

| Setting | Default |
|---|---|
| `SUBJECTS` | `CS` for Tier 1 |
| `DERIVE_CONFIDENCE_THRESHOLD` | `0.8` |
| `TERM_START` | Unset |

## Testable properties (PBT)

| Property | Rule |
|---|---|
| Writing a random rule as catalog text and parsing it gives the same rule | PBT-02 |
| `DerivedFile` and `CatalogExport` to JSON and back are unchanged | PBT-02 |
| A rule that lacks any course code from its text is never trusted | PBT-03 |
| A rule whose structure differs from its text is never trusted: swap an and/or, drop or add a child, or change an "or equivalent" | PBT-03 |
| Text with any course code is never **none**. A field not returned, with no corequisite text, is always **missing** | PBT-03 |
| A course with corequisite text is never **none** and never trusted | PBT-03 |
| Random text never crashes the parser or the gate | PBT-03 |
| Standard form is idempotent, and reordering children does not change it | PBT-03 |
| Seeding twice gives the same rows as seeding once | PBT-03 |

Generators (PBT-07) extend `tests/strategies.py`. The text writer is separate code from the parser, so a shared mistake cannot hide a bug.
