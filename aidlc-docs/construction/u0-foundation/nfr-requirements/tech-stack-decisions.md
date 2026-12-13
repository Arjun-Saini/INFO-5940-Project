# Tech Stack Decisions

The stack is fixed by technical-environment.md. U0 adds these packages from its approved list, and pins these versions.

| Item | Version | Notes |
|---|---|---|
| `sentence-transformers` | Pinned in `uv.lock` | Large, because it brings PyTorch. **Changed during code generation, 2026-12-13:** the image uses PyPI's build, which includes unused NVIDIA libraries, because the CPU-only build is not on PyPI and NFR-SEC-10 allows only PyPI. See impact Question 6 |
| `streamlit` | 1.40 or later, pinned in `uv.lock` | Needed for the container to start |
| Embedding model | `BAAI/bge-small-en-v1.5` at `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` | MIT license. Downloaded when the image is built |
| Postgres image | `pgvector/pgvector:0.8.1-pg16` | All database tests pass on it |
| Python image | `python:3.12-slim-bookworm`, pinned by digest | Python 3.12.16 |
| `uv` in the image | 0.13.6 | Same as the development laptop |
| `pip-audit` | 2.10.1 | Run with `uvx`, not an app dependency |
| `gitleaks` | 8.30.1 | Run by a `pre-commit` hook, not an app dependency |

Other units add `httpx` (U1), `ortools` (U2), and `pymupdf` and `icalendar` (U4) when they use them, so no package is installed before it is needed (SECURITY-10).
