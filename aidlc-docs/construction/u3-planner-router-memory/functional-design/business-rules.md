# U3 Business Rules

| ID | Rule | Source |
|---|---|---|
| BR-01 | A tool runs only if it is in the running spec's allowlist | MS-02 |
| BR-02 | A tool runs only if its arguments validate. Unknown argument names are rejected | FR-AGT-02, R11 |
| BR-03 | Session and student data come only from `AgentContext`. No tool input declares them | AD-12, R11 |
| BR-04 | At most 8 tool calls per request, counting rejected ones | FR-AGT-03 |
| BR-05 | The interpret stage can call only `search_courses` | AD-11, R12 |
| BR-06 | Course and section IDs from the model must exist in the catalog. Course filters must be in the active schedule | R11 |
| BR-07 | Tool results distinguish invalid arguments, missing information, no match, forbidden, unknown ID, unavailable and failed | FR-ELG-10 |
| BR-08 | A limit from the model (day, time, credits, or dropping an earlier limit) is kept only if the student's message supports it, when planning and when refining. When refining, a course is added or dropped only if the message names its code, or uses a word such as "add" or "drop" without naming any other code, because a student may name a course loosely ("drop the NLP class"). The models fill in limits nobody mentioned | NFR-COR-03, live testing |
| BR-09 | No credit range in the message means `DEFAULT_CREDIT_RANGE`, labeled default | DEC-21 |
| BR-10 | A topic outside `TOPIC_TAGS` is reported, never mapped to an invented tag | US-02 |
| BR-11 | A refinement keeps every earlier constraint it does not mention | FR-REF-01, 02 |
| BR-12 | Pinning removes a matching exclusion, and excluding removes a matching pin. The latest request wins | DEC-22, 23 |
| BR-13 | Citations not validated by Python are shown as unverified | NFR-SEC-15 |
| BR-14 | Document text reaches the model only as delimited, escaped data | MS-01 |
| BR-15 | Traces hold tool names, arguments, result kinds, timings and tokens. Never document text or tool results | FR-TRC-03 |
| BR-16 | A tool whose owner has not built it returns `unavailable`, and the agent says so. It never returns made-up results | NFR-SEC-15 |
| BR-17 | A reply after a rejected tool call is sent back to the model, at most twice. Saying "let me try again" is not an answer | FR-AGT-02, live testing |
| BR-18 | Catalog questions that name a course are looked up by Python before the model is asked, together with this student's prerequisite result. The model answers from both. If the question is whether the student can take the course, Python writes the answer from the prerequisite result and no model is used. It says that the schedule and limits were not checked | Live testing, US-04, NFR-COR-02 |
| BR-19 | If the student already has a plan, a new planning message adds to it. A new limit on the same thing replaces the old one, and the latest mention of a course wins. "Start over" or "new schedule" clears the plan first. The panel shows the whole plan before anything is solved | FR-REF-02, live testing |
| BR-20 | Topic courses start selected only if their tag is trusted and their level is 1000 to 4000 | DEC-38 |
| BR-21 | Python writes the comparison of the schedules from the results. No model is used | Live testing |
| BR-22 | A change is made to the schedule the message names, else the kept one, else schedule A. This holds for chat and for buttons | US-03, FR-REF-01 |
| BR-23 | Schedules that the separate checker rejected are recorded in the trace, also when it rejected all of them | FR-ELG-08 |
| BR-24 | When a refinement finds schedules, Python writes the whole reply: what each schedule changes compared with the one the student started from, then what to confirm and the enrollment notes (as in BR-21). The model's own text is not shown | Live testing, FR-ELG-05, NFR-SEC-15 |
| BR-25 | When a session holds more than 20 turns, the oldest are folded into the running summary by the router model in one call, keeping the 6 most recent. The summary is at most 1,200 characters and covers what was asked, answered and decided, never the structured state | FR-MEM-02 (Tier 2) |
| BR-26 | Agents that receive recent turns get the summary first, inside the escaped data markers, then up to 6 turns. The router does not get it | FR-MEM-02, MS-01 |
| BR-27 | A failed summary never fails the request: the turns are kept and the summary is retried next turn. Past 40 turns the oldest are dropped, and the summary notes that some earlier messages were not summarized. The summary text is never traced | FR-MEM-02, BR-15 |
| BR-28 | When a section swap fails because no other section of that course fits, the reply asks whether to replace the course instead. A short yes runs "replace <course> with a different course"; any other reply is routed as usual | US-07 (Tier 2) |
| BR-29 | "Nothing too heavy" also shows its lower credit target in the panel. The workload penalty weight is a setting, `WORKLOAD_PENALTY_WEIGHT`; ranking by workload waits for the workload signal (U1 and U2 Tier 2) | FR-PLN-04, US-05 |
| BR-30 | (Course edits, 2026-12-16) An edit is checked by CK-1 with the request the kept schedule was solved for. SCH-01 and SCH-02 (which also covers a course not in the catalog) refuse it: nothing is saved and the reply names the cause. SCH-05, SCH-08 and SCH-09 are warnings. SCH-03, SCH-04, SCH-06 and SCH-07 are "no longer met". SCH-10 to SCH-12 don't apply | DEC-50, FR-SEL-04 |
| BR-31 | A section choice is one section of each component from one enrollment group (SCH-02). Adding a course picks the first choice, by group and then section number, that clashes with nothing kept. If every choice clashes, the add is refused. Switching sections is an add with chosen sections and is checked the same way (G1 of the code plan) | DEC-52 |
| BR-32 | An edited schedule has `edited = true` and keeps its label. It is never labeled checked while it has a warning. A course the student added is listed in `added` and is never labeled solver-chosen | DEC-50 |
| BR-33 | The last course can't be removed: "Keep at least one course. To start over, plan again." | DEC-50 |
| BR-34 | Proposed schedules stay after an edit. Keeping one of them when the kept schedule is edited needs a second click, after "Your changes to the kept schedule will be lost." | DEC-52 |
| BR-35 | Edits become part of the request the kept schedule was solved for. An added course is added to its inclusions (pinned) and a removed one to its exclusions, with BR-12 (the latest wins). A later solve, by chat or "Find schedules", keeps them where the rules allow. A course added despite a warning can't be chosen by the solver, so that solve is infeasible and the reply says why (FR-ELG-09). Because a removed course is then excluded, SCH-06 doesn't report it as "no longer met". For the check only, courses the student added are not counted as named, so adding a completed course still warns (SCH-09; G3 of the code plan) | DEC-50, clarification Q1:A |
