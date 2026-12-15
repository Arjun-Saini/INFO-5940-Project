# Performance Test Instructions

CoursePilot serves one student on their own laptop. Load and stress tests do not apply. What matters is how long one person waits.

| Requirement | Target | Gate? |
|---|---|---|
| NFR-PERF-01 | Routing under about 3 s, a full answer under about 30 s, on an Apple Silicon laptop with 16 GB | No, only reported |
| NFR-PERF-03 | The solver stops at its time limit and returns what it has | Yes, by unit tests |

## Measure

Every request is traced. Do the end-to-end steps, then read the traces:

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select created_at, data->>'"'"'action'"'"' as action, s->>'"'"'name'"'"' as step, s->>'"'"'duration_ms'"'"' as ms from traces, jsonb_array_elements(data->'"'"'spans'"'"') s order by created_at desc limit 40"'
```

Steps can contain each other: `materials` includes its model calls, so do not add those up. Report the slowest answer as well as the usual one, and say which laptop it was.
