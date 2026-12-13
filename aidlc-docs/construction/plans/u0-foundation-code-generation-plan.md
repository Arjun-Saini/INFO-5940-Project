# Code Generation Plan: U0 Foundation (remaining work)

This plan is the single source of truth for this code generation. Design: `construction/u0-foundation/`, approved 2026-12-13.

## Context

- **Story**: MS-02 (built with U3). Supports US-04, US-11, US-14, US-17 and US-18.
- **Depends on**: nothing outside U0. The existing foundation code was built with U3.
- **Owns**: the v1 database schema, shared models, embeddings, startup, the containers and the commit checks.
- **Provides**: tables and read functions for U1, U2 and U4, and a container that starts.
- **Excludes**: ingestion and seeding (U1), solving (U2), upload and retrieval (U4), and the real UI (U5).

## Changes to shared contracts

These need a look from the units that use them, as the contract change rule requires.

| Change | Units affected |
|---|---|
| `Section.enroll_group`, default 1, so existing code and test data still work | U2, U3, U4 |
| `courses_repo.all_courses()` added. Existing functions keep their signatures | U2 |
| `.env.example`: `OLLAMA_HOST` changes and `DATABASE_URL` is removed. Teammates with an existing `.env` must update it | All |
| Database tests need the pgvector image, because the new tables store embeddings | All |

## Steps

- [x] **Step 1. Settings and dependencies.** `pyproject.toml`, `uv.lock` (add `streamlit` and `sentence-transformers`, all from PyPI. The CPU-only PyTorch build waits for impact Question 6), `app/config.py` (embedding model and revision, `SOLVER_TIME_LIMIT_S`), `.env.example`
- [x] **Step 2. Shared models.** `app/models/derived.py` (new), `app/models/courses.py` (`enroll_group`)
- [x] **Step 3. Database migration.** `app/db/migrations/0002_catalog_and_materials.sql`: `terms`, `prereq_records`, `documents`, `chunks`, `events`, `event_audit`, and `sections.enroll_group`
- [x] **Step 4. Repository reads.** `app/db/derived_repo.py` (new), `app/db/courses_repo.py` (`all_courses`, `enroll_group`, and its outdated note about semantic search)
- [x] **Step 5. Embeddings.** `app/embeddings.py`, with a `--download` command for the image build
- [x] **Step 6. Startup.** `app/startup.py`, with a hook that U1 fills with the seed
- [x] **Step 7. Placeholder page.** `app/ui/chat.py`, `.streamlit/config.toml`. Inputs have stable keys, so tests can find them
- [x] **Step 8. Containers.** `Dockerfile`, `docker-compose.yml`, `.dockerignore`
- [x] **Step 9. Supply chain checks.** `.pre-commit-config.yaml` with `gitleaks`. Scanner and SBOM commands in the README
- [x] **Step 10. Test support.** Prerequisite records for the fixture catalog covering all four statuses, a fake `derived_repo`, and rule-tree and record generators in `tests/strategies.py` (PBT-07)
- [x] **Step 11. Unit, property and boundary tests.** `tests/foundation/`: record rules (PBT-03), round trips (PBT-02), startup failures, embeddings with a fake model, no raw HTML in the UI, and only `app/embeddings.py` imports `sentence_transformers`
- [x] **Step 12. Database tests.** Migration, constraints that reject a trusted record with no rule, read-back, missing record, and cascading deletes
- [x] **Step 13. Run everything.** `pytest`, database tests, `pytest -m live`, `ruff`, `mypy`, `pip-audit`, SBOM export, `gitleaks`
- [x] **Step 14. Run the containers.** Check the items under "Done when" in a separate Compose project with a generated password, then remove it
- [x] **Step 15. Documentation.** `construction/u0-foundation/code/summary.md`, README setup steps and known limitations, and the requirements impact check

## Done when

- `docker compose up --build` starts the app at `http://localhost:8501`, and a message in the page gets a routed reply from Ollama.
- The database port is not published, the app runs as a non-root user, and images are pinned.
- The app refuses to start with the placeholder password.
- Embeddings load in the container with no internet access.
- Migrations apply to an empty database and to one that already has `0001`.
- All tests pass, and `ruff` and `mypy` are clean.

"The fixture catalog loads", from unit-of-work.md, is met by the test fixtures. Loading course data into the running app arrives with U1's seed.

## Decisions made during generation

| # | Step | Decision | Why | Requirements impact |
|---|---|---|---|---|
| G1 | 1 | Use PyPI's PyTorch build in the image, not the CPU-only one | The CPU-only build is only on PyTorch's own index, and NFR-SEC-10 says packages come only from PyPI | Question 6 in `requirements-impact-questions.md`. Measured: the image is 10.3 GB. **Replaced after code review by Question 6:A (DEC-32):** CPU-only build on Linux, 2.33 GB |
| G2 | 7 | Set Streamlit's `browser.serverAddress` to `localhost` | By default Streamlit contacts an outside service at startup to find the public IP address, which breaks TC-07. Found in the Step 14 container run | None. It makes the code meet TC-07 |

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into the design documents before more code is written, followed by the requirements impact check (team standing rules).
