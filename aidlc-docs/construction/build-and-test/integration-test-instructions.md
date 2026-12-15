# Integration Test Instructions

## 1. Database tests

They create and drop their own schema (NFR-TEST-03). Use a throwaway server and never the app's database.

```bash
PW=$(openssl rand -hex 12)
docker run -d --rm --name coursepilot-test-db -e POSTGRES_PASSWORD=$PW \
  -p 127.0.0.1:55432:5432 pgvector/pgvector:0.8.1-pg16
TEST_DATABASE_URL=postgresql://postgres:$PW@127.0.0.1:55432/postgres uv run pytest
docker stop coursepilot-test-db
```

## 2. Live tests with the real models

They need Ollama with both models. They take several minutes and should not run while someone uses the app, because both share the models.

```bash
uv run pytest -m live
```

| Scenario | Units | Test |
|---|---|---|
| A planning message becomes schedules, then one is kept (demo steps 1 to 6) | U1, U2, U3 | `tests/live/test_real_solver.py` |
| A kept schedule is refined without losing the plan | U2, U3 | `tests/live/test_real_solver.py` |
| Messages go to the right agent | U3, U4 | `tests/live/test_live.py` |
| A syllabus is searched, cited and dated (demo steps 8 to 11) | U3, U4 | `tests/live/test_live_materials.py` |
| An instruction hidden in a syllabus is not followed (MS-01) | U4 | `tests/live/test_live_materials.py` |
| Older turns are summarized | U3 | `tests/live/test_live_memory.py` |

Models do not answer the same way every time, so read a failure before you call it a bug. Run the single test again and report both results.

## 3. Evaluation, development cases

```bash
uv run python -m eval.run
```

The report is written to `eval/reports/`. Do not use `--final` for development. Those cases are frozen for the final evaluation.
