# U4 Logical Components

**Unit**: U4 Materials and Deadlines, Tier 1
All components are modules of the one `app` package (no new service, queue or cache). 🔒 marks security-critical modules (NFR-SEC-11).

| Component | Module | New or existing | Responsibility | Rules |
|---|---|---|---|---|
| UP-1 Upload validator 🔒 | `app/tools/uploads.py` | New | Ordered upload checks; produces `ValidatedPdf` or raises `UploadRejected` | BR-01, BR-02 |
| SV-3 Document service | `app/tools/documents.py` | New | Text extraction, header removal, headings, sections, chunking, embedding, IDs | BR-03 to BR-12 |
| T-5 `search_materials` | `app/tools/materials.py` (`retrieve`) | Fill contract | Full-text and vector search, RRF, top 5 | BR-13 to BR-16 |
| CV-1 Citation validator 🔒 | `app/tools/citations.py` (`validate`) | Fill contract | Cited labels, quoted dates, times and numbers, relative wording | BR-17, BR-18 |
| AG-4 Materials agent | `app/agents/materials.py` | Change | One prompt line; list the uploaded documents; append the computed-date line after validation; write the reply for extracted deadlines. Passes the request's trace to `extract_deadlines` with a wrapper, as it already does for search, because tools receive no trace (D14) | BR-19, BR-46, BR-47 |
| DT-1 Date resolver | `app/tools/dates.py` | New | Wording parser, anchor precedence, week arithmetic, America/New_York | BR-23, BR-24, BR-31 to BR-33 |
| T-6 `extract_deadlines` | `app/tools/deadlines.py` (`extract`) | Fill contract | Candidate chunks, model call, verbatim check, merge, conflicts, one write | BR-20 to BR-30 |
| T-7 `export_ics` | `app/tools/export.py` (`build`) | Fill contract | `icalendar` file from confirmed events | BR-39 to BR-43 |
| Ownership 🔒 | `app/tools/ownership.py` | Fill contract, add `require_event` | Session and active-course checks for documents and events | BR-38 |
| `documents_repo` | `app/db/documents_repo.py` | New | Insert document and chunks in one transaction; `fts_search`, `vector_search`; get document | BR-11, BR-13, BR-14 |
| `events_repo` | `app/db/events_repo.py` | New | Read and write events, conflicts, the extraction marker, audit records, anchor overrides | BR-27, BR-29, BR-34 to BR-37 |
| Deadline review | `app/tools/review.py` | New | Review rows, edit, confirm, pick, week-one override. A tools module because the service must not use the database directly (component-dependency.md, G8) | BR-33 to BR-37 |
| FN-3 Embeddings | `app/embeddings.py` | Add | `count_tokens(texts)`: the only place that may load the tokenizer (D15) | BR-08 |
| Service actions | `app/service.py` | Add | `upload_document`, `list_documents` (D12), `open_deadline_review`, `update_event`, `set_anchor_override`, `export_calendar` | sections 1 and 3 to 6 of the logic model |
| Models | `app/models/materials.py`, `events.py` | Add | `DocumentMeta`, `ValidatedPdf`, `ExtractedItem`, `ParsedWording`, `ResolvedDate`, `ReviewRow`, `EventEdit`, `EventAudit`, `AnchorOverride`; `document_id` on `CandidateEvent` | `domain-entities.md` |
| Migration | `app/db/migrations/0401_materials.sql` | New | `documents.deadlines_extracted_at`, `anchor_overrides` | `domain-entities.md` |
| Demo syllabus generator | `scripts/make_sample_syllabus.py`, output `tests/fixtures/materials/cs3780-syllabus.pdf` and an MS-01 variant | New | The team's sample syllabus | BR-44, BR-45 |
| Dependencies | `pyproject.toml`, `uv.lock` | Change | Add `pymupdf` (below version 2, G1), `icalendar`; run `pip-audit` | SECURITY-10 |

## Dependencies between components

```text
service --> UP-1 --> SV-3 --> embeddings (U0), documents_repo
service --> T-6 --> DT-1, llm (U0), events_repo
service --> T-7 --> events_repo
service --> review --> events_repo, DT-1   (update_event, set_anchor_override)
AG-4 --> T-5 --> documents_repo, embeddings
AG-4 --> CV-1, DT-1
T-5, T-6, service --> ownership
```

Text version: the service calls UP-1 then SV-3 for uploads; T-6 for the review; T-7 for export; and the review module, which uses the events repository and DT-1, for edits and overrides. The materials agent calls T-5 for passages, CV-1 to check answers and DT-1 for the computed-date line. Every entry point checks ownership first. U4 depends on U0 (database, embeddings, model client, tracing) and U3 (router intents, agent loop); nothing in U1 to U3 depends on U4 except through the existing contracts.
