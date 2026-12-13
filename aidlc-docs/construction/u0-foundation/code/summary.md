# U0 Code Summary

## Created

| File | Purpose |
|---|---|
| `app/models/derived.py` | Prerequisite rules, records, cache envelope, term info |
| `app/db/migrations/0002_catalog_and_materials.sql` | Tables for U1, U2 and U4, and `sections.enroll_group` |
| `app/db/derived_repo.py` | Reads prerequisite records and the term anchor |
| `app/embeddings.py` | Passage and query embeddings |
| `app/startup.py` | Container entry point |
| `app/ui/chat.py` | Placeholder page, replaced in U5 |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.streamlit/config.toml`, `.pre-commit-config.yaml` | Containers, web settings, secret scan |
| `tests/foundation/test_derived.py`, `test_startup.py`, `tests/fixtures/catalog/prereqs.json` | Tests and fixture records |

## Modified

`app/config.py`, `app/db/connection.py` (waits for the database), `app/db/courses_repo.py` (`all_courses`), `app/models/courses.py` (`enroll_group`), `pyproject.toml`, `uv.lock`, `.env.example`, and the shared test support. No U3 agent, router, service or tool code changed.

## For teammates

| Who | What to use |
|---|---|
| Arjun (U1) | Write to `courses`, `sections`, `topic_tags`, `prereq_records`, `terms`. Replace the body of `startup.load_courses` with the seed |
| Arjun (U2) | `courses_repo.all_courses()`, `derived_repo.get_prereqs(ids)`. A course with nothing stored comes back as `missing` |
| Sai (U4) | Tables `documents`, `chunks`, `events`, `event_audit`. `embeddings.embed_passages` and `embed_query`. Add the `DocumentMeta` and `EventAudit` models. The session row must be saved before a document is stored |
| Elise (U5) | Replace `app/ui/chat.py`. The placeholder shows replies as plain text, so Markdown marks such as `**` are visible. If you render Markdown, keep model replies from loading remote images |

## Verification, 2026-12-13

| Check | Result |
|---|---|
| Offline and database tests (Postgres 16, pgvector 0.8.1) | 308 of 308 pass |
| Live model tests | 19 of 19 pass |
| `ruff`, `mypy` | Clean |
| `pip-audit` | No known vulnerabilities |
| SBOM | CycloneDX 1.5 (99 components before the PyTorch change) |
| `gitleaks` | No leaks in the history or the new files. The commit hook runs |
| Placeholder password | The app exits with code 1 and a clear message |
| Ports | App on `127.0.0.1:8501` only. Database not published |
| App container | User `coursepilot`, no capabilities, course data read-only |
| Embeddings with no network | Work |
| Browser, through the container, to Ollama | "I need 2 ML electives and no Friday classes" returned the right interpretation |

## Known issues

- Fixed after review (Question 6:A, DEC-32): the image is 2.33 GB, down from 10.3 GB, now that Linux uses PyTorch's CPU-only build. Rebuilt and rechecked: it starts, embeds text and routes messages. `pip-audit` is still clean.
- No course data is loaded until U1, so course searches find nothing in the running app.
- Linux and Windows hosts have not been tested.
