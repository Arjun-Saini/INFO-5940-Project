# U1 NFR Design Patterns

## Security

| Threat | Pattern | Rule |
|---|---|---|
| Malformed or hostile catalog response (MC-05) | Every field has a type and a length limit. Responses over 50 MB are refused | SECURITY-05, 13 |
| Request sent to another host | The host is a constant, HTTPS only, no redirects. Term and subjects are checked against a pattern first | SECURITY-05, 11 |
| Instructor details published | Allow-list of fields in the adapter, plus a test that searches the committed export for instructor fields and NetID-shaped values | DEC-31 |
| Instructions hidden in catalog text (MS-01) | Delimiters, a fixed answer format and the enum. No tools are offered. Prerequisites never use the description | NFR-SEC-11 |
| Edited data file (MC-04) | The seed validates everything and runs the whole gate again | SECURITY-13 |
| SQL injection | Parameterized SQL in `app/db` only | NFR-SEC-05 |
| A wrong rule trusted | Six checks, then the Pydantic and database rules from U0 | SECURITY-11, 15 |

**Remaining risk.** Someone who edits the catalog text, the rule and the score together can create a trusted rule. The files are committed, so code review and Git history cover this.

## Reliability

| Concern | Pattern |
|---|---|
| Catalog timeouts, connection failures and 5xx responses | 30 s timeout, 3 tries, waiting 1 s then 2 s. Other errors fail at once |
| Load on Cornell's server | One request per subject, at least 1 s apart |
| Interrupted run | Each result is saved as it arrives. Files are written to a temporary file and then renamed, so a crash never leaves half a file |
| Interrupted seed | One transaction |
| Invalid data at startup | Startup stops with a message naming the file, not its contents (SECURITY-15) |

## Performance

Offline, about 5 minutes for CS. A second run makes no model calls. Progress is logged per course. The seed adds well under a second to startup.

## Security Baseline compliance

| Rule | Status |
|---|---|
| 05, 10, 11, 13, 15 | Compliant by design. `httpx` is the only new package, pinned in `uv.lock` |
| 01, 03 (adapted) | Compliant by design: HTTPS to the catalog, structured logs without catalog text |
| 04, 09 | No change from U0 |
| 02, 06, 07, 08, 12, 14 | N/A (C4:A) |

No blocking findings.

## Property-based testing compliance

PBT-02, 03 and 07: properties listed in `domain-entities.md`. PBT-08 and 09: compliant, configured in U0. Others: advisory.
