# Component Methods

These are signatures and purposes only. **Business rules are designed per unit in Functional Design.** Every input and output type is a Pydantic v2 model (TC-02), and every string field gets an explicit maximum length, with values set in NFR Requirements (SECURITY-05). Type names are proposals that Functional Design may refine without changing a method's role.

---

## 1. Shared Models (`app/models/`, FN-9)

| File | Main models |
|---|---|
| `courses.py` | `Meeting(days, start, end, start_date, end_date)`, `Section(section_id, component, meetings, credits)`, `Course(course_id, cross_listings, title, description, credits, components, sections, prereq_field: PrereqField)` |
| `derived.py` | `PrereqRule` (technical-environment.md §6.2), `PrereqStatus` (enum: `none`, `trusted`, `uncertain`, `missing`), `PrereqRecord(course_id, status, rule, source_text, model_score, failed_checks)`, `TopicTag(tag: TopicTagEnum, confidence, justification, uncertain)`, `WorkloadSignal(score, cues)`, `RequirementCategory(name, rule: CategoryRule, status, source_text)`, `GateResult(trusted, failed_checks)`, `DerivedRecordEnvelope(input_hash, model, prompt_version, created_at, payload)` |
| `planning.py` | `Interpretation(hard: HardConstraints, soft: SoftPreferences, credit_range: CreditRange(min, max, is_default), topic_sets: list[TopicSet], inclusions, exclusions)`, `ConstraintChanges(replace_sections, add_hard, remove, pin, exclude, set_credit_range)`, `PrereqStatus` (enum: `met`, `unmet`, `needs_confirmation`), `CheckPrereqsOutput`, `SolveProblem(interpretation, courses, eligibility, completed, current sections, sections to swap)`, `Schedule(label, sections, credits, workload, preferences_met, conditions, enrollment_notes: list[EnrollmentNote], solver_chosen: list[course_id])`, `SolveResult(kind: Literal["schedules", "infeasible", "timeout"], schedules, conflicts, rejected)`, `CheckReport(ok, violations)` |
| `materials.py` | `DocumentMeta`, `Chunk(chunk_id, course_id, document_id, heading, pages, text)`, `Passage(label: "C1"…, chunk)`, `Citation(chunk_id, document, section, pages, text)`, `CitationCheck(valid, problems)`, `RewrittenQuery(queries, course_filters, date_range)` |
| `events.py` | `CandidateEvent(event_id, course_id, assignment, original_wording, interpreted: datetime | date | None, all_day, source_chunk_id, status: EventStatus, anchor_source)`, `EventStatus` (enum: `awaiting_review`, `confirmed`, `conflict`, `tbd`), `EventEdit`, `EventAudit(event_id, at, before, after)` |

---

## 2. Service Facade: `app/service.py` (SV-1)

Every function creates a `Trace`, runs inside `errors.top_level(trace)`, validates its inputs, loads and saves `SessionState` when it uses session state, and returns a validated response model.

| Method | Input | Output | Purpose |
|---|---|---|---|
| `handle_message(session_id: str, text: str)` | text ≤ max length | `ChatResponse` | Chat entry point: routes the message, then runs the planner (phase 1 or a refinement), the materials agent, a clarifying question, or the out-of-scope reply |
| `list_courses(session_id)` (U5, 2026-12-15) | | `CourseCatalog(term, courses: list[CourseChoice])` | What the completed-courses list offers: every ingested course with its title, and the courses that only prerequisite rules mention, by code (US-01) |
| `course_details(session_id, course_ids: list[str])` (U5, 2026-12-15) | `require_catalog_course` | `list[CourseDetails]` | Title, prerequisite status, rule, source text, reason and whether the rule is uncertain, for this student (US-04, FR-UI-03) |
| `set_completed_courses(session_id, completed: list[str], reported_equivalents: list[str])` | course IDs, free text | `SessionSnapshot` | Sidebar updates (US-01) |
| `solve_confirmed(session_id, interpretation: Interpretation)` | edited panel | `PlanResponse` | "Find schedules": runs phase 2 through SV-2, then the planner's explanation call (Q1:C) |
| `apply_changes(session_id, changes: ConstraintChanges)` | pin, exclude, credit-range edit | `PlanResponse` | Button edits re-run phase 2 directly (DEC-22) |
| `add_course(session_id, course_id, sections: list[str] \| None = None)` (course edits plan, 2026-12-16; G1) | `require_catalog_course`; a kept schedule must exist | `ScheduleEdit` (`schedule` with `warnings` and `no_longer_met`, `refused: str \| None`) | Adds the course with its first section choice that clashes with nothing (or the sections given), checks it (DEC-50), saves it and the pin unless refused. Adding a course already kept with other `sections` switches its sections |
| `remove_course(session_id, course_id)` (2026-12-16) | the course must be kept | `ScheduleEdit` | Removes it unless it is the last course; checks the rest and saves the exclusion (DEC-50, 51, BR-35) |
| `course_groups(session_id, course_id)` (2026-12-16) | `require_catalog_course` | `list[SectionGroup]` (enrollment group, one section of each component, `clashes_with`) | Every section choice, by group and section number, at most 60, for switching (DEC-52, G1) |
| `keep_schedule(session_id, label: str)` | `"A"`, `"B"` or `"C"` | `SessionSnapshot` | Sets the active schedule (FR-SEL-01) |
| `upload_document(session_id, course_id: str, filename: str, data: bytes)` | `require_active_course`, ≤ 20 MB | `DocumentMeta` | Runs SV-3 for a course in the active schedule |
| `list_documents(session_id)` (U4, 2026-12-15) | | `list[DocumentMeta]` | The session's uploaded documents for its active courses, for the upload page and the Deadline review picker |
| `open_deadline_review(session_id, document_id: str)` | `require_document` | `list[ReviewRow]` (U4 design, 2026-12-14) | Runs `extract_deadlines` the first time (cached in `events_repo` after that), then returns the rows |
| `update_event(session_id, event_id: str, edit: EventEdit)` | `require_event`, plus the edited date, time or status | `CandidateEvent` | Edit, resolve a conflict, fill a TBD date, or confirm. Writes an `EventAudit` (FR-DL-07) |
| `set_anchor_override(session_id, course_id: str, anchor: date)` | `require_active_course` | `list[ReviewRow]` (U4 design, 2026-12-14) | Per-course week-one override. Re-resolves the course's events |
| `export_calendar(session_id)` | | `IcsFile(filename, content: bytes) \| NothingToExport` | Download button, through `export_ics` |
| `sign_up(username, password, confirm, session_id: str \| None = None)` (direct edits plan, 2026-12-16) | FR-ACC-01 rules | `Account(username, session_id)` | Makes an account. With a guest's `session_id`, the account takes over that session, unless another account owns it (FR-ACC-03) |
| `sign_in(username, password)` (direct edits plan, 2026-12-16) | | `Account` | One message for every failure, and the lockout (FR-ACC-02) |
| `conversation(session_id)` (direct edits plan, 2026-12-16) | | `list[tuple[str, str]]` | The stored turns, to show the chat again after sign-in (FR-ACC-04) |
| `week_ahead(session_id, today: date \| None = None)` (direct edits plan, 2026-12-16) | | `WeekLoad` | The next 7 days for the active courses (FR-DL-09) |
| `add_deadline(session_id, course_id, name, when: datetime \| date, note="")` (direct edits plan, 2026-12-16) | `require_active_course`, name ≤ 100, note ≤ 300 | `ReviewRow` | A confirmed, student-added deadline, audited (FR-DL-08) |
| `own_deadlines(session_id)` (direct edits plan, 2026-12-16) | | `list[ReviewRow]` | The student's added deadlines for the active courses |
| `remove_deadline(session_id, event_id, reason="")` / `restore_deadline(session_id, event_id)` (direct edits plan, 2026-12-16) | `require_event`, reason ≤ 300 | `None` | Soft delete with the reason, and restore. Both audited, and conflicts worked out again (FR-DL-07, 08) |
| `removed_deadlines(session_id)` (direct edits plan, 2026-12-16) | | `list[CandidateEvent]` | The removed deadlines, for restoring |
| `developer_mode()` (direct edits plan, 2026-12-16) | | `bool` | `DEVELOPER_MODE` from the settings. Replaces `can_see_all_traces` (DEC-46) |
| `list_traces(session_id, *, page_loads=False)` / `trace_stats(shown)` (direct edits plan, 2026-12-16) | refuses unless `developer_mode()` | `list[TraceDetail]` / `TraceStats` | Trace viewer. Returns every session's recent traces in developer mode, and refuses with "This page isn't available." otherwise, reading nothing (DEC-46, NFR-SEC-08). Until 2026-12-16 it took `all_sessions` and showed students their own traces |

---

## 3. Router: `app/router.py` (AG-1)

| Method | Input | Output | Purpose |
|---|---|---|---|
| `route_message(text: str, state: SessionState, *, trace: Trace)` | | `RouteDecision(intent, details, confidence, clarifying_question)` | Router-model classification with structured output, plus clarification decided from both state and confidence |
| `_needs_clarification(decision: RouteDecision, state: SessionState)` | | `str \| None` | Deterministic checks for ambiguous references (for example two 8 AM sections) and the confidence threshold |

---

## 4. Agent Loop: `app/agents/loop.py` (AG-2)

| Item | Signature | Purpose |
|---|---|---|
| `AgentContext` | `AgentContext(session_id, active_course_ids, completed_courses, reported_equivalents, interpretation)` | **Built by the service from server-side `SessionState`, never from model output (AD-12).** Passed to every tool |
| `ToolSpec` | `ToolSpec(name, description, input_model: type[BaseModel], output_model: type[BaseModel], fn: Callable[[InputModel, AgentContext], OutputModel])` | One allowlisted tool. A test checks that no `input_model` declares a session ID or student-data field |
| `AgentSpec` | `AgentSpec(name, system_prompt, model, tools: dict[str, ToolSpec], max_calls: int = 8, finalizer: Callable[[LoopResult], R])` | Agent definition (Q6:A) |
| `run_agent` | `run_agent(spec: AgentSpec, messages: list[dict], *, context: AgentContext, trace: Trace) -> R` | Runs the loop: allowlist check → validate the arguments → run the tool → return the result or a structured error → repeat until there is a final answer or the budget runs out. Rejected and invalid calls are never run (MS-02) |
| `ToolError` | `ToolError(kind: Literal["invalid_args", "unknown_tool", "missing_info", "no_match", "forbidden", "unknown_id", "failed"], message)` | Structured errors the model can see and correct (FR-ELG-10, FR-AGT-02) |

## 5. Planner Agent: `app/agents/planner.py` (AG-3)

| Method | Input | Output | Purpose |
|---|---|---|---|
| `interpret(text, state, *, trace)` | | `Interpretation` | Phase 1, run with `INTERPRET_SPEC`, so it **cannot call `solve_schedule`**. Applies `DEFAULT_CREDIT_RANGE` when no range is given and maps topic phrases to `TOPIC_TAGS` |
| `refine(text, decision, state, *, trace)` | | `PlanResponse` | Refinement loop, run with `REFINE_SPEC`, that resolves the reference into `ConstraintChanges` and calls the `solve_schedule` tool (Follow-up 1:A) |
| `explain(result: SolveResult, before: Schedule \| None = None)` | | `str` | Compares the schedules after phase 2, or with `before`, says what each one changes. Written by Python, so it is always true (U3 BR-21, BR-24) |
| `INTERPRET_SPEC` | | `AgentSpec` | Allowlist: `search_courses` **only** (AD-11) |
| `REFINE_SPEC` | | `AgentSpec` | Allowlist: `search_courses`, `check_prereqs`, `check_requirements`, `solve_schedule` |

## 6. Materials Agent: `app/agents/materials.py` (AG-4)

| Method | Input | Output | Purpose |
|---|---|---|---|
| `run(text, decision, state, *, trace)` | | `ChatResponse` | Answers a question with citations, validated by CV-1 with one retry. Unverified answers are labeled |
| `rewrite_query(text, state, *, trace)` | | `RewrittenQuery` | Router-model rewrite. `REWRITE_ENABLED` switches it off for evaluation (Tier 2) |
| `MATERIALS_SPEC` | | `AgentSpec` | Tools: `search_materials`, `extract_deadlines`, `export_ics` |

---

## 7. Tools: `app/tools/`

| Tool or method | Input model | Output model | Notes |
|---|---|---|---|
| `search_courses(args: SearchCoursesInput, ctx)` | query, level, days, credits (the term comes from configuration) | `SearchCoursesOutput(courses[≤10])` | T-1 |
| `check_prereqs(args: CheckPrereqsToolInput, ctx)` | course_id (`require_catalog_course`) | `CheckPrereqsOutput(status, rule_text, source_text, reason)` | T-2. The tool wrapper fills `completed_courses` and `reported_equivalents` from `ctx`, then calls the pure `check_prereqs(CheckPrereqsInput, …)` from technical-environment.md §6.2. The model can't claim courses the student hasn't entered |
| `check_requirements(args: CheckRequirementsToolInput, ctx)` | proposed course IDs (`require_catalog_course`), with completed courses from `ctx` | `CheckRequirementsOutput(categories: list[CategoryProgress])` | T-3, Tier 2 |
| `solve_schedule(args: SolveScheduleInput, ctx)` | `ConstraintChanges` (every course and section ID passes `require_catalog_*`), with state from `ctx` | `PlanResponse` | T-4, in `solve_tool.py`. Calls `planning.solve_with_checks` |
| `planning.solve_with_checks(interpretation, changes, ctx)` | | `SolveResult` | SV-2: gather candidates → prerequisite results → `solver.solve` → `checker.check` on each → drop failures, log them and list them in `rejected` for the trace |
| `solver.solve(problem: SolveProblem, *, time_limit_s)` | candidates, eligibility, constraints, preferences | `SolveResult` | SO-1 |
| `checker.check(schedule: Schedule, problem: SolveProblem)` | | `CheckReport` | CK-1. Independent of the solver |
| `search_materials(args: SearchMaterialsInput, ctx)` | queries, plus optional course filters (`require_active_course`) and document filters (`require_document`). The default filter is the active schedule's courses | `SearchMaterialsOutput(passages[≤5])` | T-5 |
| `citations.validate(answer: DraftAnswer, evidence: list[Passage])` | | `CitationCheck` | CV-1 |
| `extract_deadlines(args: ExtractDeadlinesInput, ctx)` | document_id (`require_document`). The course calendar context is built server-side from the anchors | `ExtractDeadlinesOutput(events)` | T-6. Resolves dates through DT-1 |
| `dates.resolve(wording_parts: RelativeDate, anchors: AnchorSet)` | | `ResolvedDate(value, all_day, anchor_source)` | DT-1 |
| `dates.week_range(today: date)` | | `tuple[date, date]` | DT-1, Monday–Sunday (DEC-25) |
| `dates.today()` | | `date` | `TODAY_OVERRIDE` or the current date in America/New_York |
| `export_ics(args: ExportIcsInput, ctx)` | **none** (an empty model), with the session from `ctx` | `IcsFile \| NothingToExport` | T-7. Confirmed events of `ctx.session_id` for the active schedule's courses only |
| `ownership.require_document(ctx, document_id)` / `require_event(ctx, event_id)` / `require_active_course(ctx, course_id)` / `require_catalog_course(course_id)` / `require_catalog_section(section_id)` | | the owned record, or `ToolError(forbidden \| unknown_id)` | OW-1 |
| `uploads.validate(filename, data: bytes)` | | `ValidatedPdf` or raises `UploadRejected` | UP-1 |
| `documents.ingest(course_id, pdf: ValidatedPdf)` | | `DocumentMeta` | SV-3 |

---

## 8. Ingestion: `app/ingest/`

| Method | Input | Output | Purpose |
|---|---|---|---|
| `CourseSource.fetch(term: str, subjects: list[str])` (protocol) | | `CatalogExport` | IN-1 |
| `ClassRosterSource.fetch(...)` | | `CatalogExport` | `httpx`, with Pydantic validation of every response |
| `prereq_status.classify(field: PrereqField)` | present and text, or absent | `Literal["none", "text", "missing"]` | IN-2, pure |
| `derive.prereq_rule(source_text: str)` | | `RuleDraft` | IN-3. The trust gate judges it when the seed runs |
| `derive.topic_tags(source_text: str, vocabulary: list[str])` | | `TagDraft` | IN-3 |
| `derive.workload(course: Course)` | | `WorkloadSignal` | IN-3, Tier 2 |
| `derive.requirement_categories(doc_text: str)` | | `list[RequirementCategory]` | IN-3 → IN-4, Tier 2 |
| `trust_gate.check_rule(rule: PrereqRule \| None, source_text: str, score: float, threshold: float)` | | `GateResult` | IN-4, checks (a)–(f), pure |
| `trust_gate.check_category(category, source_text, score)` | | `GateResult` | IN-4, pure |
| `cache.load(term: str)` / `cache.save(file: DerivedFile)` | | `DerivedFile` / `None` | IN-5. One file per term, `data/derived/<term>.json`, listed by course. Saved after each result |
| `cache.input_hash(kind, text, model, prompt_version)` | | `str` | IN-5. A saved result is reused only if its hash matches |
| `anchor.derive(sections: list[Section], override: date \| None)` | | `date` | IN-6 |
| `main(argv)` | `--term`, `--subjects` | exit code | IN-7 |
| `seed.load(data_dir: Path)` | | `SeedReport` | IN-8. Replaces the term's rows in one transaction. Re-validates both files and runs the whole trust gate, because trust is never stored in the files |

---

## 9. Foundation

| Method | Output | Purpose |
|---|---|---|
| `config.get_settings()` | `Settings` | FN-1. Cached. Refuses to start on the placeholder password |
| `llm.chat(model, messages, tools=None, *, think: bool, trace)` | `LLMResult` | FN-2 |
| `llm.chat_structured(model, messages, schema: type[T], *, think: bool, trace)` | `T` | FN-2. Retries once, then raises `StructuredOutputError` |
| `embeddings.embed_passages(texts: list[str])` / `embeddings.embed_query(text: str)` | `list[list[float]]` / `list[float]` | FN-3. Separate because bge models need an instruction on queries only. Materials search only |
| `startup.main()` | exit code | Checks settings, waits for the database, migrates, seeds, then starts Streamlit (U0 design decision 3) |
| `db.connection.get_conn()` (context manager) | `psycopg.Connection` | FN-4. Rolls back on error |
| `db.migrate.run()` | `None` | FN-4 |
| `state.load_state(session_id)` / `state.save_state(session_id, state)` | `SessionState` / `None` | FN-6 |
| `state.SessionState.append_turn(user, assistant)` | `None` | FN-6 |
| `tracing.Trace` / `trace.span(name, **attrs)` (context manager) / `tracing.record_trace(trace)` | | FN-7 |
| `tracing.get_logger(name)` | `logging.Logger` | FN-7. Structured JSON on stdout |
| `errors.top_level(trace)` (context manager) | | FN-8. Catches, logs and turns errors into `UserFacingError` |
| Repositories: `courses_repo.*`, `derived_repo.*`, `sessions_repo.*`, `documents_repo.*` (including `fts_search` and `vector_search`), `events_repo.*` (including `audit`), `traces_repo.*` | Pydantic models | FN-5. All SQL is parameterized |

## 10. Evaluation: `eval/`

| Method | Output | Purpose |
|---|---|---|
| `eval.run.main(argv)` | report files | EV-1. Options: `--suite`, `--final`/`--dev`, `--rewrite on\|off` |
| `eval.suites.<name>.run(config: EvalConfig)` | `SuiteResult(counts, metrics, failures)` | One per suite in requirements §7 |
