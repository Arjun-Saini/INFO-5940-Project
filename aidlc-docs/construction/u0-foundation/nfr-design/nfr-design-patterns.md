# U0 NFR Design Patterns

U3's `nfr-design-patterns.md` already covers argument validation, parameterized SQL, the tool allowlist, the top-level error handler and the JSON logger. This file adds the rest.

| Concern | Pattern | Rule |
|---|---|---|
| Network exposure | The app is published on `127.0.0.1:8501` only. The database has no published port | SECURITY-01, 04 (adapted) |
| Container hardening | Non-root user, all Linux capabilities dropped, `no-new-privileges`, course data mounted read-only | SECURITY-09 |
| No default credentials | Compose refuses to start without `POSTGRES_PASSWORD`, and the settings reject the placeholder | SECURITY-09 |
| Web settings | Streamlit XSRF protection on, usage statistics off, error details hidden, 20 MB upload limit | SECURITY-04, 05, 09 |
| Output escaping | Pages never use `unsafe_allow_html`. A test checks this | SECURITY-05 |
| Supply chain | Images pinned by tag or digest, `uv sync --locked`, the embedding model pinned by commit, scanner, SBOM | SECURITY-10, 13 |
| Fail closed | Startup stops on bad settings, a failed migration or invalid course data. A missing record gives `needs_confirmation` | SECURITY-15 |
| Two layers on trust | The "trusted needs a rule and no failed checks" rule is in Pydantic and in the database | SECURITY-11 |
| Auditable changes | `event_audit` stores the time and the before and after values. There are no accounts, so the session is the actor | SECURITY-13 |
| Offline at runtime | Model hub access is switched off in the image. Streamlit's address is set, so it does not look up the public IP address at startup | TC-07 |

## Known limitations, to be stated in the README

- Streamlit cannot set custom security headers (NFR-SEC-04).
- Data at rest relies on the laptop's disk encryption (NFR-SEC-01).

## Security Baseline compliance

| Rule | Status |
|---|---|
| 01, 03, 04 (adapted) | Compliant by design |
| 05, 09, 10, 11, 13, 15 | Compliant by design. Verified in U0 code review |
| 02, 06, 07, 08, 12, 14 | N/A (C4:A) |

No blocking findings.

## Property-based testing compliance

PBT-02, 03 and 07: properties listed in `domain-entities.md`. PBT-08 and 09: compliant, already configured. Others: advisory.
