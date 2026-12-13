# U0 Domain Entities

## New models (`app/models/derived.py`)

| Entity | Fields |
|---|---|
| `PrereqRule` | `op` (`course`, `course_or_equiv`, `and`, `or`), `course`, `children` |
| `PrereqStatus` | `none`, `trusted`, `uncertain`, `missing`. Different from the eligibility result (`met`, `unmet`, `needs_confirmation`) in `tools/prereqs.py`, so it is named `RecordStatus` in code |
| `PrereqRecord` | `course_id`, `status`, `rule`, `source_text`, `model_score`, `failed_checks` |
| `DerivedRecordEnvelope` | `input_hash`, `model`, `prompt_version`, `created_at`, `payload` |
| `TermInfo` | `term`, `anchor`, `anchor_source` (`derived` or `override`) |

**Changed:** `Section` gains `enroll_group` (default 1).

## New tables (`app/db/migrations/0002_catalog_and_materials.sql`)

| Table | Key | Main columns |
|---|---|---|
| `terms` | `term` | `anchor`, `anchor_source`, `loaded_at` |
| `prereq_records` | `term, course_id` | `status`, `rule`, `source_text`, `model_score`, `failed_checks`, `input_hash`, `model`, `prompt_version`, `derived_at`. Constraints for BR-U0-03 to 05 |
| `documents` | `document_id` | `session_id`, `course_id`, `filename`, `page_count`, `uploaded_at` |
| `chunks` | `chunk_id` | `document_id`, `heading`, `page_start`, `page_end`, `text`, text-search column, `embedding` (384) |
| `events` | `event_id` | `session_id`, `document_id`, `course_id`, `assignment`, `original_wording`, `due_date`, `due_at`, `all_day`, `source_chunk_id`, `status`, `anchor_source` |
| `event_audit` | `id` | `event_id`, `at`, `before`, `after` |
| `sections` (changed) | | adds `enroll_group` |

U0 adds the `documents` and `event_audit` tables only. Their Pydantic models, `DocumentMeta` and `EventAudit`, are added in U4 (team note, 2026-12-13).

Requirement categories and workload signals get no tables, because they are deferred (DEC-28) or Tier 2.

## Testable Properties

| Property | Category | Rule |
|---|---|---|
| `PrereqRule`, `PrereqRecord` and the envelope survive JSON round trips | Round-trip | PBT-02 |
| No `PrereqRecord` that breaks BR-U0-03 to 05 can be created | Invariant | PBT-03 |
| A record read back from Postgres equals the one written | Round-trip | PBT-02 |
| Shared generators build valid rule trees and records for U1 and U2 tests | Generators | PBT-07 |
