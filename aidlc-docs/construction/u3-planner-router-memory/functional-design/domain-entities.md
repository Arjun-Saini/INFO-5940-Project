# U3 Domain Entities

| Entity | Key fields | Module |
|---|---|---|
| `RouteDecision` | intent, details, confidence, clarifying question, resolved message | `app/models/chat.py` |
| `RouteDetails` | course IDs, resolved section IDs, assignment, scope (`catalog` or `materials`) | `app/models/chat.py` |
| `PendingClarification` | original message, intent, question, options | `app/models/chat.py` |
| `ChatResponse` | trace ID, intent, reply, interpretation, schedules, citations, verified flag, calendar file | `app/models/chat.py` |
| `AgentContext` | session ID, active courses, completed courses, reported equivalents, interpretation, working schedule (frozen) | `app/models/agent.py` |
| `ToolError` | kind, message | `app/models/agent.py` |
| `ToolSpec`, `AgentSpec`, `LoopResult` | see component-methods.md section 4 | `app/agents/loop.py` |
| `Interpretation`, `ConstraintChanges`, `Schedule`, `SolveResult`, `PlanResponse` | see component-methods.md section 1 | `app/models/planning.py` |
| `SessionState` | completed courses, equivalents, interpretation, candidates, active schedule, turns (up to 40, normally 6 to 20), running summary (up to 1,200 characters), pending clarification, schema version | `app/state.py` |
| `PendingClarification` (Tier 2 fields) | `yes_no`: a yes-or-no question, where a short yes picks the first option. `ClarifyOption.request`: the request to run when that option is chosen | `app/models/chat.py` |
| `Schedule` (course edits, 2026-12-16) | new `edited: bool`, `added: list[CourseId]`, `warnings: list[str]`, `no_longer_met: list[str]` (each ≤ 40 items) | `app/models/planning.py` |
| `ScheduleEdit` (2026-12-16) | `schedule: Schedule`, `refused: str \| None` (≤ 300) | `app/models/planning.py` |
| `SectionGroup` (2026-12-16) | `group: int`, `sections: list[Section]`, `clashes_with: list[str]` | `app/models/planning.py` |
| `EvalCase`, `SuiteResult`, report | a labeled case with `reviewed`; counts, totals, latencies and tokens per suite; the Markdown and JSON report | `eval/harness/` |

## Testable Properties

| Property | Category | Rule |
|---|---|---|
| `SessionState` and `RouteDecision` survive JSON round trips | Round-trip | PBT-02 |
| For any sequence of model tool calls, at most 8 run and none outside the allowlist runs | Invariant | PBT-03 |
| A refinement never drops a constraint it did not mention | Invariant | PBT-03 |
| Adding to a plan never loses an earlier limit the message does not mention | Invariant | PBT-03 |
| Every course and credit count in the comparison matches the schedules | Invariant | PBT-03 |
| The changes listed after a refinement, applied to the starting schedule, give the new schedule | Invariant | PBT-03 |
| No course is both pinned and excluded after a refinement | Invariant | PBT-03 |
| Normalizing a course code twice equals normalizing it once | Idempotence | advisory |
| Routed course IDs always appear in the message, recent turns or state | Invariant | PBT-03 |
| After any number of turns, no turn is lost: every turn is either still held or was folded into the summary, and at most 40 are held | Invariant | PBT-03 |
| `conversation()` never returns more than 6 turns plus one summary message | Invariant | PBT-03 |
