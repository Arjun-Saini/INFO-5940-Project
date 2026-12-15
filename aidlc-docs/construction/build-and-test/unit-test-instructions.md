# Unit Test Execution

These tests are offline and need no models. Model calls are replaced by scripted answers (NFR-TEST-02). Tests that need a database are skipped unless `TEST_DATABASE_URL` is set, see `integration-test-instructions.md`.

```bash
uv run pytest
uv run pytest --cov=app --cov-report=term-missing
uv run ruff check . && uv run mypy app
```

| Folder | What it tests |
|---|---|
| `tests/foundation` | Settings, model loop, tracing, the layer rules between modules |
| `tests/ingest` | Catalog import, prerequisite rules and their trust gate (U1) |
| `tests/eligibility` | Prerequisites, solver and checker, mostly property-based (U2) |
| `tests/planner` | Router, planner, refinement, memory (U3) |
| `tests/materials` | Uploads, search, citations, dates, deadlines, calendar file (U4) |
| `tests/ui` | Both pages, with Streamlit's test tool (U5) |
| `tests/eval` | The evaluation runner |

- **Expected**: no failures. Coverage of at least 80% on the code named in NFR-TEST-04.
- **A longer property-based run**: `HYPOTHESIS_PROFILE=explore uv run pytest tests/eligibility tests/ui/test_text.py`
- **A failing property-based test** prints the smallest example that fails. Add that example as its own test when you fix it.
