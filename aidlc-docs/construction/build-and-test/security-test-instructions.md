# Security Test Instructions

## Dependencies

```bash
uv export --locked --no-dev --no-emit-project --format requirements.txt -o /tmp/requirements.txt
uvx pip-audit@2.10.1 -r /tmp/requirements.txt --disable-pip --require-hashes
```

Expected: "No known vulnerabilities found".

## Secrets

```bash
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:v8.30.1 git --redact /repo
git ls-files .env
```

Expected: "no leaks found" for the whole history, and the second command prints nothing. The commit hook checks only what is being committed, so it does not replace this scan.

## Covered by the test suite

| Risk | Tests |
|---|---|
| Unsafe uploads | `tests/materials/test_uploads.py` |
| Another session's documents or deadlines | `tests/materials/test_service_actions.py`, `test_materials_database.py` |
| Instructions hidden in a syllabus | `tests/live/test_live_materials.py` |
| HTML, links or images from a model or a syllabus | `tests/ui/test_text.py`, `test_chat_page.py` |
| Private text in an error message or the UI's log | `tests/ui/test_chat_page.py` |

## By hand

`docker compose ps` must show the ports on `127.0.0.1` only.
