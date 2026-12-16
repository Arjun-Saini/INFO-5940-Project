# U3 Business Logic Model

Covers README techniques 1 (multi-agent design), 2 (intent identification) and 3 (tool calling).

## 1. Request flow

`handle_message(session_id, text)`:

1. Validate the input, start a trace, load `SessionState`.
2. If a clarifying question is pending and this reply picks one of its options, resume the original request. No model call.
3. Otherwise the router classifies the message.
4. If the decision carries a clarifying question, save it as pending and return it.
5. Otherwise dispatch by intent.
6. Append the turn, save state, record the trace. Any error becomes a generic message.

| Intent | Goes to | Tools it may call |
|---|---|---|
| `plan_schedule` | Planner, interpret stage | `search_courses` |
| `refine_schedule` | Planner, refine stage | `search_courses`, `check_prereqs`, `check_requirements`, `solve_schedule` |
| `ask_course_info`, scope `catalog` | Planner, catalog stage (new, Question 3) | `search_courses`, `check_prereqs` |
| `ask_course_info`, scope `materials` | Materials agent | `search_materials`, `extract_deadlines`, `export_ics` |
| `ask_deadline`, `export_calendar` | Materials agent | same |
| `out_of_scope` | Fixed reply | none |

Every message is routed afresh, so a topic switch re-routes by itself. A `refine_schedule` with no schedule yet is treated as `plan_schedule`.

## 2. Intent identification

**Step 1, model.** `ROUTER_MODEL` gets the labels with examples, the last 3 turns, a short state summary and the new message. It returns a flat JSON record: intent, confidence, course IDs, scope, optional question. Invalid output is retried once; a second failure asks a generic question rather than guessing.

**Step 2, Python.**
- Course codes are normalized, then dropped unless they appear in the message, recent turns or session state. A 3B model can invent them.
- References such as "my 8am" are found by pattern, not by the model. "Before 9am" and "after 5pm" are constraints, not references.
- Clarification is decided in this order:

| Check | Result |
|---|---|
| "The 8am" matches two or more sections | Ask which, listing them |
| "The 8am" matches no section | Say so and ask which class |
| "When is it due?" after two or more assignments were mentioned | Ask which assignment |
| Confidence below 0.6 | Ask the model's question, or a generic one |

## 3. Agent loop

`run_agent(spec, messages, context, trace)`, shared by both agents:

1. Call the model with only this spec's tools, temperature 0, thinking off.
2. No tool calls: stop with a final answer.
3. For each requested call, in order: check the allowlist, validate arguments, run the tool with the server-built context, check the output type, add the result or a structured error to the conversation.
4. Every requested call uses budget, including rejected ones. After 8, remaining requests are refused and the model gets one last turn with no tools, to report what it verified and what is unresolved.
5. The spec's finalizer turns the loop result into the agent's output.

## 4. Planner agent

- **Interpret.** Loop, then one structured call that extracts a flat draft. Python builds the `Interpretation`: default credit range, vocabulary mapping, topic sets (trusted tags at levels 1000 to 4000 pre-selected, the rest listed), inclusions and exclusions checked against the catalog. The reply is written by Python. If there already is a plan, the new one is merged into it (BR-19).
- **Refine.** Loop. The model receives the current interpretation, the working schedule and any section the router already resolved. The reply is accepted as a change only if `solve_schedule` succeeded, and Python then writes it: the courses and sections each schedule adds, removes or moves (BR-24). "Replace CS 2850 with something else" drops the course and fills the gap. A section ID followed by its type ("CS 4820-202 DIS") and a time such as "9:00 AM" are accepted. Any other malformed or unknown argument is refused. An unknown argument's error lists the valid names, so the model can correct itself.
- **Explain.** Python writes it, with no model call: the courses all schedules share, what each one adds or changes, which courses the solver chose, the preferences met, what to confirm, and enrollment notes.
- **Catalog.** Loop. If no tool returned data, the answer is replaced by "I couldn't find that in the catalog", so the model cannot answer from memory. For a course named in the question, Python first looks up its entry and runs the prerequisite check for this student (BR-18). "Can I take CS 4320?" is a catalog question, not a new plan, and Python writes the answer from the prerequisite result.

## 5. Materials agent

Receives the active courses and up to 6 recent turns, never the planner's solver output. Passages are relabeled `[C1]`, `[C2]` across all searches in a request. The draft goes to the citation validator with one retry. If validation fails or is not built yet, the answer is marked unverified. With no active schedule, it replies without calling a model.

## 6. Handoff

`keep_schedule(session_id, label)` sets the active schedule. Its course IDs become `active_course_ids` in the next request's context, which is all the materials agent sees of planning.

## 7. Running summary (Tier 2)

`service.handle_message`, after appending the turn (BR-25 to BR-27):

1. If the session holds 20 turns or fewer, stop.
2. Otherwise call the router model once, thinking off, with the current summary and the turns to fold (all but the 6 most recent), each quoted as data. It returns the new summary, at most 1,200 characters.
3. On success, replace the summary and drop the folded turns. On failure, keep everything and try again next turn. If more than 40 turns are held, drop the oldest and add a note to the summary.

`SessionState.conversation()` returns the summary (if any) as one quoted message, then up to 6 recent turns. The router still reads its 3 recent turns only.

## 8. No other section fits (Tier 2)

When `solve_schedule` was asked to replace a section and the result is infeasible with "<course> has no other section that fits", the refine reply names the course and asks whether to replace it instead (BR-28). The question is saved as a yes-or-no pending clarification whose first option is the request "replace <course> with a different course". A short yes resumes that request through the refine stage; anything else is routed normally.

## 8a. Editing the kept schedule (2026-12-16)

`add_course` and `remove_course` follow F5a in `services.md` and BR-30 to BR-35. Example (US-26): kept A is CS 2024, CS 3700, CS 3780 and CS 4787. Adding CS 4820 takes its first group that clashes with nothing; the checker reports SCH-04 (a Friday meeting), so A is saved as "Edited by you" with "No class on Fri" no longer met. Adding CS 4789 instead gives SCH-05 (prerequisites not met) as a warning.

## 9. Evaluation suites (Tier 2)

`uv run python -m eval.run` runs the routing and session-memory suites (U3) with the real models and solver on the FA26 catalog in memory, and writes `eval/reports/<time>.md` and `.json`. The routing suite calls only the router. The session-memory suite runs scripted conversations through `app.service` and compares the state after every step. Cases live in `eval/cases/{dev,final}/<suite>/` and are never read by the app (FR-EVAL-05).
