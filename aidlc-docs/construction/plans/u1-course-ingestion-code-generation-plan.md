# Code Generation Plan: U1 Course Ingestion, Tier 1

This plan is the single source of truth for this code generation. Design: `construction/u1-course-ingestion/`, approved 2026-12-13. Plan approved by the team 2026-12-13.

## Context

- **Stories**: US-17, US-18, and the course-description part of MS-01. Provides data for US-01 to US-04.
- **Depends on**: U0 (schema, shared models, `llm.chat_structured`, startup hook).
- **Owns**: `app/ingest/`, the write side of `courses_repo` and `derived_repo`, and `data/catalog/` and `data/derived/`.
- **Provides**: the real FA26 CS catalog, prerequisite records, topic tags and the week-one anchor, in the format of the fixture catalog (IP-1).
- **Excludes**: eligibility and solving (U2), showing enrollment notes (U5), and Tier 2: workload signals, MATH, and the evaluation suites. Requirement categories are deferred (DEC-28).

## Changes to shared contracts

| Change | Units affected |
|---|---|
| `Course.enrollment_note`, default empty (DEC-34) | U5 shows it |
| `Course.forbidden_overlaps`, default empty (DEC-35) | U2 enforces it |
| `SUBJECTS` in `.env.example` becomes `CS`, the approved Tier 1 scope. Teammates with an existing `.env` should update it | All |
| The app now refuses to start if a file in `data/` is invalid | All |

No U3 code changes.

## Steps

- [x] **Step 1. Settings and dependency.** `pyproject.toml`, `uv.lock` (add `httpx`), `app/config.py` (`subjects`, `derive_confidence_threshold`, `term_start`), `.env.example`. *FR-ING-01, 07, 11*
- [x] **Step 2. Shared models and migration.** `app/models/courses.py`, `app/db/migrations/0101_catalog_notes.sql`, `courses_repo` reads. *DEC-34, DEC-35*
- [x] **Step 3. Source adapter.** `app/ingest/sources/base.py`, `app/ingest/sources/class_roster.py`: allow-list of fields, Ithaca sections only, meeting merge, skipped-course list, 10% limit, retries. *US-17, MC-05, DEC-31, DEC-33*
- [x] **Step 4. Pure rules.** `app/ingest/prereq_status.py`, `rule_text.py` (parser and standard form), `trust_gate.py`, `anchor.py`. *US-17, US-18, DEC-26, DEC-29, DEC-36*
- [x] **Step 5. Derivation and saved results.** `app/ingest/derive.py` (prompts, delimiters, tag enum), `app/ingest/cache.py` (input hash, write then rename). *US-18, MS-01*
- [x] **Step 6. Command.** `app/ingest/__main__.py`: options, progress, report, exit codes. *US-17*
- [x] **Step 7. Seed.** `app/ingest/seed.py`, write side of `courses_repo` and `derived_repo`, `app/startup.py` calls the seed. *US-17, MC-04*
- [x] **Step 8. Test support.** A small recorded catalog response with made-up instructor fields, to prove they are removed. A rule-to-text writer, separate from the parser, in `tests/strategies.py`. *PBT-07*
- [x] **Step 9. Unit and property tests.** `tests/ingest/`: every US-17 and US-18 criterion, all properties in `domain-entities.md`, adapter failures, cache hits make no model call, a stopped run continues, injected text in a description (MS-01), and the import rules. *NFR-TEST-05(d), (f)*
- [x] **Step 10. Database tests.** Seed twice, seed after a data change, a failed seed keeps the old rows, an edited rule is not trusted, and the new columns read back. *US-17, MC-04*
- [x] **Step 11. Real run.** Ingest FA26 CS. Run it again and confirm there are no model calls and the derived file is unchanged. Check the export for instructor details. Compare every trusted rule with its catalog text by hand. *US-17, US-18*
- [x] **Step 12. Run in the containers.** Load the real data in a separate Compose project, check row counts and a search, restart it, then remove it. *US-17*
- [x] **Step 13. Run everything.** `pytest`, database tests, `pytest -m live`, `ruff`, `mypy`, `pip-audit`, `gitleaks`
- [x] **Step 14. Documentation.** `construction/u1-course-ingestion/code/summary.md`, README setup steps, and the demo script in `stories.md` (Impact Q4:A, see below). Then the requirements impact check

## Demo script

U1 can check course codes, tags, prerequisite status and the August 24 anchor, so Step 14 updates those. The exact schedules A, B and C in step 4 of the script need the real solver. They are marked as pending there and filled in when U3 connects the solver.

## Done when

- `uv run python -m app.ingest --term FA26 --subjects CS` completes, and `data/` is ready to commit.
- The app starts with the real catalog. Starting it again gives the same rows.
- A second ingestion run makes no model calls.
- No instructor name or NetID is in `data/`.
- Every trusted rule has been compared with its catalog text.
- All tests pass, and `ruff` and `mypy` are clean.

## Decisions made during generation

| # | Step | Decision | Why | Requirements impact |
|---|---|---|---|---|
| G1 | 3 | An enrollment group with any section outside Ithaca is dropped whole | Keeping only its Ithaca sections could leave a discussion with no lecture, which would look like a complete course | None. It carries out DEC-33. No FA26 group is split across campuses |
| G2 | 4 | The parser refuses "or" lists with bare commas, such as "A, B or C" | The catalog may use the comma to mean "and". Reading it as "or" could give a false `met` | None. It makes check (f) stricter, as DEC-26 intends. No FA26 text is affected |
| G3 | 11 | If the model gives no valid rule twice, that outcome is saved, and the gate still reports every reason it can | The first real run had 5 such courses. They were asked again on every run, against FR-ING-10, and the student would have seen no mention of "permission of instructor", which US-04 requires | None. It makes the code meet FR-ING-10 and US-04 |
| G4 | 11 | The rule prompt tells the model to leave out conditions that are not courses and score those rules 0.2 or lower. Three more invented examples | Invalid answers fell from 5 to 1. Rules matching a clear text rose from 15 to 17 of 18, including CS 2800 and CS 3780. The gate did not change | None |

**Step 11 comparison:** all 17 trusted rules match their catalog text. There was no wrong trusted rule to record.

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into the design documents before more code is written, followed by the requirements impact check (team standing rules).
- The prompt may be adjusted on the FA26 texts. The trust gate may not be loosened to accept more rules.
- **Condition from the team's approval (2026-12-13):** if the Step 11 comparison finds a trusted rule that is wrong, `data/` is never edited by hand. The fix goes in the prompt or the structure parser, or the rule stays uncertain. Each case is recorded in the table above and in the code summary.
