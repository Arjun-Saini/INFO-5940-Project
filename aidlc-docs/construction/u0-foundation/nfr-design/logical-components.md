# U0 Logical Components

| Component | Location | Responsibility |
|---|---|---|
| App container | `Dockerfile`, `docker-compose.yml` service `app` | Runs `app/startup.py`, then Streamlit. Reaches Ollama on the host through `host.docker.internal` |
| Database container | `docker-compose.yml` service `db` | Postgres 16 with pgvector and a named volume. Reachable only from `app` |
| Startup | `app/startup.py` | Settings, database wait, migrations, seed hook |
| Embeddings | `app/embeddings.py` | One shared model per process |
| Derived data reads | `app/db/derived_repo.py` | Prerequisite records and the term anchor |
| Web settings | `.streamlit/config.toml` | Security and upload settings |
| Commit checks | `.pre-commit-config.yaml` | `gitleaks` |
| Test database | Throwaway container, documented in the README | Database tests only |

No queues, caches or circuit breakers: one user, one process and local services.
