# NFR Requirements (project-wide)

Run once, for every unit. The requirements in `requirements.md` section 5 stay as they are. This file fixes the values they left open.

## Limits (SECURITY-05)

| Item | Limit |
|---|---|
| Chat message | 2,000 characters (already in U3) |
| Search query | 200 characters (already in U3) |
| Upload | 20 MB, also set as Streamlit's upload limit |
| Course title, description, prerequisite text | 300, 5,000 and 3,000 characters |
| Rule tree | 6 levels, 40 courses |
| Document chunk | 10,000 characters |
| Courses per term | 2,000 |

## Performance

| Item | Value |
|---|---|
| Routing and full answer | Soft targets of 3 s and 30 s (NFR-PERF-01). Measured from `total_latency_ms` and the model spans in each trace. Reported as median and maximum |
| Model call timeout | 120 s (already in U3) |
| Solver time limit | 5 s per solve, setting `SOLVER_TIME_LIMIT_S` (NFR-PERF-03) |
| Class Roster request timeout | 30 s, with 3 attempts. Ingestion only |
| Database connection timeout | 5 s |

Memory is tight on a 16 GB laptop: `qwen3:8b` needs about 6 GB and Docker Desktop is allotted about 8 GB here. Teammates can lower Docker's limit to 4 GB or switch to `qwen3:4b`.

## Reliability

Single user on one laptop, so there is no uptime target, failover or backup. Course data is rebuilt from `data/`. Session data lives in the database volume.

## Security

The C4:A split applies without changes. Values chosen here:

| Rule | Choice |
|---|---|
| SECURITY-10 scanner | `pip-audit`, run before each pull request. A known vulnerability is fixed, or recorded with a reason in the build instructions |
| SECURITY-10 SBOM | CycloneDX 1.5 file exported from `uv.lock` |
| NFR-SEC-16 secret scan | `gitleaks` on every commit |
| SECURITY-13 model integrity | The embedding model is pinned to one commit and loaded from `safetensors` files |

## Testing

`hypothesis` is the property-testing framework (PBT-09). The test profile uses a fixed seed with shrinking on (PBT-08). Database tests use a separate throwaway Postgres container bound to `127.0.0.1`. The app's own database port is never published.
