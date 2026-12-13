# Design Plan: U0 Foundation (remaining work)

**Stages covered by this gate**: Functional Design (minimal), NFR Requirements (project-wide, minimal), NFR Design
**Story**: MS-02 (already implemented with U3). U0 also supports US-04, US-11, US-14, US-17 and US-18 with tables and contracts.

## Plan

- [x] List what U3 already built: config, errors, tracing, LLM wrapper, agent loop, ownership checks, state, migration runner, session and trace storage, fakes, import-boundary tests
- [x] Functional Design: `functional-design/`
- [x] NFR Requirements: `nfr-requirements/`
- [x] NFR Design: `nfr-design/`
- [x] Check Security Baseline and PBT rules
- [x] Check the impact on requirements and user stories: `requirements-impact-questions.md`
- [x] Team approval, with a review from at least one teammate other than Arjun (2026-12-13, reviewed by the whole team)
- [x] Carry decisions 1 to 3 into `technical-environment.md` and decision 8 into the application design

## Question categories considered

| Category | Result |
|---|---|
| Business logic, domain model, data flow | Fixed by component-methods.md and technical-environment.md. The choices left are listed in "Decisions to review" |
| Error handling, reliability, availability | Fixed by NFR-SEC-15. Single local user, so there is no uptime target |
| Scalability | N/A: one user on one laptop |
| Performance | Soft targets fixed by NFR-PERF-01. Limits are proposed in `nfr-requirements.md` |
| Security | Fixed by the Security Baseline split (C4:A). Tool choices are proposed below |
| Tech stack | Fixed, except the scanner, SBOM and secret-scan tools, proposed below |

No open questions block this gate.

## Decisions to review

| # | Decision | Why |
|---|---|---|
| 1 | `OLLAMA_HOST` in `.env` becomes `http://localhost:11434`. Compose sets `host.docker.internal` for the container | Checked 2026-12-13 on macOS: `host.docker.internal` works inside a container but not on the host, so host-run ingestion would fail. Changes technical-environment.md section 2 |
| 2 | Compose builds `DATABASE_URL` from `POSTGRES_PASSWORD`, so it leaves `.env.example` | One place to set the password. Changes technical-environment.md section 2 |
| 3 | New module `app/startup.py`: check settings, wait for the database, migrate, seed, then start Streamlit | The UI may import only the service layer (rule R1), so startup work needs its own place. Changes technical-environment.md section 1 |
| 4 | U0 creates the tables for documents, chunks, events and event audit records | Sai can start U4 without waiting for a schema |
| 5 | A minimal chat page that calls `handle_message` | Proves the container works end to end. Elise replaces it in U5 |
| 6 | `Section` gains `enroll_group` (default 1) | Cornell ties lectures, discussions and labs to an enrollment group. Without it, the solver could combine a lecture with another group's discussion. Shared contract used by Saifei's and Sai's units |
| 7 | `pip-audit`, `uv export --format cyclonedx1.5` and `gitleaks` run as pinned tools, not app dependencies | Nothing extra ships in the image |
| 8 | No embeddings on courses yet. `search_courses` keeps keyword, code and tag search | No Tier 1 requirement needs semantic course search |
