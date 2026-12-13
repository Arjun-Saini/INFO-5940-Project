# U3 NFR Design (light)

| Concern | Pattern | Rule |
|---|---|---|
| Argument validation | Pydantic with `extra="forbid"`, string and list length limits, numeric bounds | SECURITY-05 |
| SQL | Parameterized, in `app/db/` only | SECURITY-05 |
| Least capability | Allowlist per agent stage | SECURITY-11 |
| Error handling | One top-level handler: log with the trace ID, return a generic message, fail closed | SECURITY-09, 15 |
| Logging | One JSON logger to stdout, no document text | SECURITY-03 |
| Password | The app refuses to start on the placeholder | SECURITY-09 |
| Dependencies | `uv.lock` committed, only packages this slice uses | SECURITY-10 |
| Deserialization | JSON and Pydantic only | SECURITY-13 |
| Latency | Thinking off, request timeout on model calls, budget of 8 | NFR-PERF-01, 04 |

Limits: chat message 2000 characters, search query 200, course list 30, conversation turns kept 40, model call timeout 120 seconds.

N/A here: SECURITY-01 and 04 (Docker and UI, owned by U0/U5). The scanner and SBOM choice stay with U0.

**Tier 2 (2026-12-13).** The running summary is model output from student and syllabus text, so it is passed only inside the escaped data markers (MS-01), limited to 1,200 characters, never traced (BR-15), and its failure never fails a request (SECURITY-15). Evaluation case files are validated with Pydantic and are never read by the app (FR-EVAL-05; dependency rule R10). The summarizer adds one router-model call about every 15 turns (NFR-PERF-01).
