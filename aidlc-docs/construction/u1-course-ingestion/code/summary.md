# U1 Code Summary: Course Ingestion, Tier 1

`uv run python -m app.ingest` turns Cornell's public catalog into two committed files. The app checks both files and loads them every time it starts.

## What was built

| Where | What |
|---|---|
| `app/ingest/sources/` | `CourseSource` interface and the Class Roster adapter (allow-list of fields, Ithaca only, retries) |
| `app/ingest/prereq_status.py`, `rule_text.py`, `trust_gate.py`, `anchor.py` | Pure rules: status, structure parser, trust gate, week-one anchor |
| `app/ingest/derive.py` | Prompts and model calls |
| `app/ingest/cache.py` | The data files, input hashes, and writing without leaving half a file |
| `app/ingest/seed.py` | Files to Postgres, running the whole trust gate each time |
| `app/ingest/__main__.py` | The command and its report |
| `app/db/` | Migration `0101_catalog_notes.sql`, and the write side of `courses_repo` and `derived_repo` |
| `app/models/courses.py` | `Course.enrollment_note`, `Course.forbidden_overlaps` |
| `data/catalog/FA26.json`, `data/derived/FA26.json` | The real FA26 CS data |

## The FA26 run (2026-12-13, `qwen3:8b`)

| Measure | Result |
|---|---|
| Courses | 76 saved. 10 skipped, all taught only at Cornell Tech. None invalid |
| Sections | 454 |
| Prerequisites | 31 none, 17 trusted, 28 uncertain, 0 missing |
| Topic tags | 80, of which 18 are uncertain |
| Week-one anchor | 2026-08-24 |
| Second run | 0.8 s, no model calls, both files identical |

**Manual comparison.** All 17 trusted rules were compared with the original catalog text, and all are right. No case had to be fixed or left uncertain, and `data/` was never edited by hand.

Of the 18 texts that Python can read without doubt, the model got 17 right. For CS 4701 it dropped 6 courses, and the gate caught it. The prompt was adjusted on these texts, so 17 of 18 is not an independent accuracy figure.

## Checks

| Check | Result |
|---|---|
| Offline and database tests | 429 pass |
| Live tests | 19 of 19 pass |
| `ruff`, `mypy`, `pip-audit`, `gitleaks` | Clean |
| Containers | The real data loads, a restart gives the same rows, and an invalid file stops startup |
| Instructor details | None of the 175 NetIDs or the instructors' last names appear in `data/`. A test checks the fields and looks for NetID-shaped text |

## Decisions during generation

G1 to G4 in the code generation plan. None changes a requirement.

## Known limits

- Topic tags are the model's judgment and have not been measured. Some are arguable: CS 5306 (Crowdsourcing) is tagged `ml`, and CS 4701 is tagged only `ai`. The student can edit the list before solving.
- Someone who edits the text, the rule, the score and the hash together can create a trusted rule. Code review and Git history cover this.

## For U2

- **Twins can disagree.** CS 4820 lists prerequisites but its twin CS 5820 lists none, so CS 5820 would give `met`. The same is true of CS 4789 and CS 5789.
- **The `ml` set includes PhD-level courses** such as CS 6758, pre-selected under DEC-16. The fill pool limit (DEC-27) does not apply to topic sets.
- **Rules use codes as written.** U2 has to decide whether completing CS 5780 meets a rule that asks for CS 3780.
