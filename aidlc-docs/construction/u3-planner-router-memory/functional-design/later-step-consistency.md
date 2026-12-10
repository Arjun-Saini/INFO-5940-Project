# Consistency With the Later Steps

Requested at plan approval: "please read the remaning steps to make sure your implementation is consistent with the later steps". Checked against README techniques 4 to 12, units U1, U2, U4 and U5, and the Build and Test rules.

| Later step | What it needs from U3 | How it is met |
|---|---|---|
| 4 RAG (U4) | Passages the agent can cite across several searches | Passages are relabeled, so C1 means one passage per request, not one per search |
| 5 Query rewriting (U4) | A place to rewrite before searching, with an off switch | `materials.rewrite_query`, and the `REWRITE_ENABLED` setting. Today it returns the raw question, which is the "off" case |
| 6 Grounded citations (U4) | Validate, retry once, else show as unverified | Built around `citations.validate`. Until that exists, every answer is marked unverified |
| 7 Rules and solver (U2) | One solving path, refinements that keep earlier limits | `planning.apply_changes` plus the `solve_with_checks` contract. A change with no solution leaves the saved limits alone |
| 8 Session memory (U3 Tier 2) | Recent turns, all messages stored, room for a summary | `turns`, the `messages` table and an empty `summary` field. The summarizer is not built |
| 9 Review and export (U4) | Return a calendar file without showing it to the model | `ChatResponse.calendar_file`. The model sees only the event count |
| 10 Observability (U5) | Tell routing, retrieval and answer errors apart | Traces hold the intent, tools, chunk IDs and cited labels. Never document text |
| 11 Evaluation (U5) | Run the router alone, vary the threshold, read state after each turn | `route_message` needs no database. `ROUTER_CONFIDENCE_THRESHOLD` is a setting. `get_session` returns the state |
| 12 Hosting (U0, U5) | `streamlit run` must be able to import `app` | `app` is an installed package |
| Build and Test | Offline tests, live tests, a database schema that is thrown away | `pytest`, `pytest -m live`, `TEST_DATABASE_URL` |

## Open point

"What's due this week?" (US-16) reaches the materials agent, but no tool lists confirmed events. U4 needs to add that lookup in `materials.run` when it builds US-16.
