# U1 Logical Components

| Module | Job | May import |
|---|---|---|
| `app/ingest/__main__.py` | Command, progress, report | Everything in `app/ingest` |
| `app/ingest/sources/base.py` | `CourseSource` protocol, `CatalogCourse`, `CatalogExport` | `app.models` |
| `app/ingest/sources/class_roster.py` | Cornell adapter | `httpx`, `base` |
| `app/ingest/prereq_status.py` | None, text or missing (pure) | `app.models` |
| `app/ingest/rule_text.py` | Structure parser and standard form (pure) | `app.models` |
| `app/ingest/trust_gate.py` | Checks (a) to (f) (pure) | `rule_text`, `app.models` |
| `app/ingest/derive.py` | Prompts and model calls | `app.llm`, `app.models` |
| `app/ingest/cache.py` | Read and write `data/derived/` | `app.models` |
| `app/ingest/anchor.py` | Week-one anchor (pure) | `app.models` |
| `app/ingest/seed.py` | Files to database | `cache`, `trust_gate`, `prereq_status`, `anchor`, `app.db` |
| `app/db/courses_repo.py`, `derived_repo.py` | Write side: replace one term's rows | `psycopg` |

`seed` imports neither `derive` nor the Cornell adapter, so the running app never loads `httpx` through ingestion or calls the model at startup. An import test checks this.

```text
Class Roster API --> class_roster --> data/catalog/FA26.json ----+
                                            |                    |
                                            v                    v
                        Ollama <--> derive --> data/derived/ --> seed --> Postgres
                                                                  |
                                                                  +-- trust_gate (every start)
```

In words: ingestion turns the catalog into two committed files. At every app start, the seed checks both files, runs the trust gate, and loads Postgres.
