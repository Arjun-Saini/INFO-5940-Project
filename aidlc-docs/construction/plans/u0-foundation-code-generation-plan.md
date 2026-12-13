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

- [ ] **Step 1. Settings and dependencies.** `pyproject.toml`, `uv.lock` (add `streamlit` and `sentence-transformers`, with CPU-only PyTorch in the Linux image), `app/config.py` (embedding model and revision, `SOLVER_TIME_LIMIT_S`), `.env.example`
- [ ] **Step 2. Shared models.** `app/models/derived.py` (new), `app/models/courses.py` (`enroll_group`)
- [ ] **Step 3. Database migration.** `app/db/migrations/0002_catalog_and_materials.sql`: `terms`, `prereq_records`, `documents`, `chunks`, `events`, `event_audit`, and `sections.enroll_group`
- [ ] **Step 4. Repository reads.** `app/db/derived_repo.py` (new), `app/db/courses_repo.py` (`all_courses`, `enroll_group`, and its outdated note about semantic search)
- [ ] **Step 5. Embeddings.** `app/embeddings.py`, with a `--download` command for the image build
- [ ] **Step 6. Startup.** `app/startup.py`, with a hook that U1 fills with the seed
- [ ] **Step 7. Placeholder page.** `app/ui/chat.py`, `.streamlit/config.toml`. Inputs have stable keys, so tests can find them
- [ ] **Step 8. Containers.** `Dockerfile`, `docker-compose.yml`, `.dockerignore`
- [ ] **Step 9. Supply chain checks.** `.pre-commit-config.yaml` with `gitleaks`. Scanner and SBOM commands in the README
- [ ] **Step 10. Test support.** Prerequisite records for the fixture catalog covering all four statuses, a fake `derived_repo`, and rule-tree and record generators in `tests/strategies.py` (PBT-07)
- [ ] **Step 11. Unit, property and boundary tests.** `tests/foundation/`: record rules (PBT-03), round trips (PBT-02), startup failures, embeddings with a fake model, no raw HTML in the UI, and only `app/embeddings.py` imports `sentence_transformers`
- [ ] **Step 12. Database tests.** Migration, constraints that reject a trusted record with no rule, read-back, missing record, and cascading deletes
- [ ] **Step 13. Run everything.** `pytest`, database tests, `pytest -m live`, `ruff`, `mypy`, `pip-audit`, SBOM export, `gitleaks`
- [ ] **Step 14. Run the containers.** Check the items under "Done when" in a separate Compose project with a generated password, then remove it
- [ ] **Step 15. Documentation.** `construction/u0-foundation/code/summary.md`, README setup steps and known limitations, and the requirements impact check

## Done when

- `docker compose up --build` starts the app at `http://localhost:8501`, and a message in the page gets a routed reply from Ollama.
- The database port is not published, the app runs as a non-root user, and images are pinned.
- The app refuses to start with the placeholder password.
- Embeddings load in the container with no internet access.
- Migrations apply to an empty database and to one that already has `0001`.
- All tests pass, and `ruff` and `mypy` are clean.

"The fixture catalog loads", from unit-of-work.md, is met by the test fixtures. Loading course data into the running app arrives with U1's seed.

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into the design documents before more code is written, followed by the requirements impact check (team standing rules).
