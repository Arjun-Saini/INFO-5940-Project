# U4 NFR Design Patterns

**Unit**: U4 Materials and Deadlines, Tier 1
**NFR source**: the project-wide NFR requirements (`u0-foundation/nfr-requirements/`) and `requirements.md` section 5. U4 adds no new NFR requirement
**Plan answers used**: Q9 (upload limits), Q10 (no file kept), Q11 (one transaction), Q3 (lazy extraction)

## 1. Security patterns

| Pattern | Where | What it does | Requirement |
|---|---|---|---|
| Fail-closed validation gate | UP-1 `uploads.validate` | Ten ordered checks (BR-01). The size and signature are checked before the parser sees the bytes. Only a `ValidatedPdf` reaches SV-3, so no other path can skip the checks | NFR-SEC-05, NFR-SEC-11, MS-03 |
| Bounded parsing | SV-3 | At most 20 MB, 100 pages, 500 chunks, 30 s of extraction, 10,000 characters per chunk. PyMuPDF reads from memory, never from a path, and the document is closed in a `with` block on every path | NFR-SEC-15, MS-03 |
| Compute, then commit once | SV-3, T-6, `update_event`, `set_anchor_override` | All work is done before the write, and each write is one transaction. Any error rolls back, so no partial document, chunk, event or audit record remains | MS-03, NFR-SEC-15 |
| Generic messages, detailed logs | Request handler, UP-1 | The student sees one of the BR-02 messages. The log and trace get the reason, `trace_id`, size and page count, never file content, paths or stack traces in the UI | NFR-SEC-09, NFR-SEC-15 |
| Session-scoped access | `ownership.require_document`, `require_event`, `require_active_course`; repositories | Every ID from the model or the UI is checked against the session and the active schedule. Every repository query filters by `session_id` in parameterized SQL | NFR-SEC-05, MS-02 |
| Untrusted document text | AG-4, T-6 | Document text reaches models only inside `<untrusted_data>` (with the closing tag escaped, as the U3 loop already does). Prompts say to ignore instructions inside | NFR-SEC-11, FR-ING-14, MS-01 |
| Model output as untrusted input | T-6, CV-1 | Extraction output is schema-validated, its wording must be found in the chunk, and dates are computed by Python. Answers pass CV-1, with one retry, before they are shown as verified | NFR-COR-01, FR-MAT-07, MS-01 |
| Append-only audit | `event_audit` (trigger from U0), `events_repo` | Each change writes its audit record in the same transaction. Records cannot be updated | NFR-SEC-13, FR-DL-07 |
| Data minimization | SV-3 | The PDF bytes are discarded after processing. Only text chunks, embeddings and the filename are kept | NFR-PRIV-02, Q10 |
| Local only | All | PyMuPDF, bge-small, Ollama and Postgres all run on the laptop. No document text leaves it | NFR-PRIV-01 |

## 2. Resilience patterns

| Situation | Behavior |
|---|---|
| Ollama down or slow during extraction | Nothing stored; `deadlines_extracted_at` stays empty; "Couldn't find the deadlines right now. Try again." The next open retries (BR-30). The upload and search are not affected |
| Ollama down during a question | The existing U3 handling: "The local model isn't responding..." |
| Two opens of the same review at once | Row lock on the document; the second writer finds extraction done and reads the stored rows (BR-29) |
| Citation validation fails twice | The answer is shown labeled unverified (existing AG-4 flow) |
| Database error | Transaction rolls back; generic message; error logged with `trace_id` |

No retries are added beyond these: the app is single-user and local, and a retry is one click.

## 3. Performance patterns

| Concern | Design | Expected on the M3, 16 GB (NFR-PERF-01 is a soft target) |
|---|---|---|
| Upload time | No model call at upload (Q3). Embedding with bge-small on the CPU | About 2 to 5 s for a 6-page syllabus |
| Extraction time | Python picks candidate chunks first (BR-21), so only chunks with date words are sent to the model, one call per chunk, thinking off (NFR-PERF-04). Done once per document | About 10 to 30 s the first time a review is opened; instant afterwards |
| Question time | 5 passages only; one retry at most | Within the existing 30 s soft target |
| Retrieval | GIN index on `chunks.search` (U0). Vector search is a scan over one session's chunks (hundreds at most), so no vector index is needed in Tier 1 | Well under 1 s |

## 4. Scalability

Not applicable beyond the limits above: one student, one laptop, one session at a time (technical-environment.md). The per-document limits (100 pages, 500 chunks) bound the work of any one request.

## 5. Security Baseline compliance (U4 design)

| Rule | Status | Rationale |
|---|---|---|
| SECURITY-01 | Adapted for local use (as project-wide) | No new data at rest outside Postgres on the laptop; no network transfer |
| SECURITY-02, 06, 07, 08, 12, 14 | N/A | Set project-wide in `aidlc-state.md` (local single-user app, no auth, no network intermediaries) |
| SECURITY-03 | Compliant (adapted) | Upload rejections, extraction failures and validation failures are logged with `trace_id`; no file content or secrets in logs |
| SECURITY-04 | N/A for U4 | No new web surface; the Streamlit UI is U5 |
| SECURITY-05 | Compliant | Pydantic models with maximum lengths for every new input (`EventEdit`, `AnchorOverride`, filenames, tool inputs); size and signature checks on uploads; parameterized SQL |
| SECURITY-09 | Compliant | Generic messages to the student; no default credentials added |
| SECURITY-10 | Compliant at code stage | `pymupdf` and `icalendar` are added with pinned versions in `uv.lock`, and `pip-audit` runs again (code plan step) |
| SECURITY-11 | Compliant | Security-critical logic in dedicated modules: `uploads.py` (UP-1), `citations.py` (CV-1), `ownership.py`. Defense in depth: validation, ownership checks, verbatim wording check, citation validation, database constraints. Misuse cases MS-01 to MS-03 handled (`business-logic-model.md` section 7). Rate limiting: N/A, local single-user |
| SECURITY-13 | Compliant | No `pickle`, `eval` or `exec`; JSON and Pydantic only; append-only event audit |
| SECURITY-15 | Compliant | Every external call (PyMuPDF, Postgres, Ollama, embeddings) has explicit handling, `with` blocks or transactions for cleanup, and fails closed |

## 6. PBT compliance (Partial: PBT-02, 03, 07, 08, 09 blocking)

| Rule | Status | Rationale |
|---|---|---|
| PBT-01 | Compliant (advisory) | Testable properties listed in `business-rules.md` |
| PBT-02 | Compliant | Round-trips: `.ics` export (NFR-TEST-05(e)), date wording parse, new models' JSON |
| PBT-03 | Compliant | Invariants for DT-1, CV-1 normalization, chunking, fusion and extraction |
| PBT-07 | Compliant | New shared generators in `tests/strategies.py` |
| PBT-08 | Compliant | Shrinking on, seeds printed (project setting) |
| PBT-09 | Compliant | `hypothesis`, as project-wide |
