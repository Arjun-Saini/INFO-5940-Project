# Build and Test Summary

2026-12-15, branch `u5/ui` (U0 to U5, Tier 1), on an Apple M2 laptop with 16 GB, Ollama 0.40.21, `qwen3:8b` and `llama3.2:3b`.

## Build

| Check | Result |
|---|---|
| App image (`docker compose build`) | Success, 2.5 GB. Built from the cache. **A build from nothing was not repeated** |
| Start and health check | `ok`. 76 courses and 454 sections loaded |
| `ruff check`, `mypy` | Clean |

## Tests

| Kind | Result |
|---|---|
| Unit and database tests | 886 of 886 passed, 98.9% coverage |
| Live tests with the real models | **47 of 47 passed, in two runs.** In the first run 32 passed and the 15 syllabus tests failed, because the embedding model was not installed on this Mac outside Docker. With the model in place, those 15 passed |
| Evaluation, routing (development cases) | 10 of 10 |
| Evaluation, session memory (development cases) | 9 of 9 steps in 2 conversations |
| End to end in the browser | Demo steps 1 to 13 as expected. See the U5 code summary |
| Dependencies (`pip-audit`) | No known vulnerabilities |
| Secrets (`gitleaks`, 47 commits) | None found |
| Load and stress tests, contract tests | Not applicable: one local user, one application |

Evaluation report: `eval/reports/20261215T211405Z.md`. No teammate has reviewed its cases yet, and there are few of them.

## Time against NFR-PERF-01 (reported, not a gate)

| What | Target | Measured |
|---|---|---|
| Routing | about 3 s | Evaluation: median 2.9 s, 95th percentile 6.3 s. In the app: 4.5 to 5.3 s |
| Full answer in the app | about 30 s | Usually 16 to 37 s. Once 112 s, cause unknown |

**Both targets are missed part of the time.** The app was slower than the evaluation. The reason was not studied.

## Not done

- Google Calendar import of the `.ics` file (Sai). No result is recorded yet.
- The final, frozen evaluation cases, and 6 of the 8 evaluation suites (U5 Tier 2).
- A screen reader, phones, and other browsers.
- Review of the two new service actions (D1) and the merge of pull request 2.

## Overall

- **Build**: success
- **Tests**: pass
- **Ready for the demo**: yes, from this branch. `main` does not have the interface until pull request 2 is merged
