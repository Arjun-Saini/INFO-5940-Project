"""The only module the UI calls (AD-02): chat, plus one function per button.

Each call is traced and runs inside the top-level error handler. `handle_message` reports an error
in its response. The button actions raise UserFacingError, whose message is safe to show.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime

from pydantic import TypeAdapter, ValidationError

from app import accounts, memory
from app.agents import materials, planner
from app.config import get_settings
from app.errors import UploadRejected, top_level
from app.errors import UserFacingError as UserFacingError
from app.models.accounts import Account
from app.models.agent import ToolFailure
from app.models.chat import MAX_MESSAGE_CHARS, ChatInput, ChatResponse, RouteDecision, SessionId
from app.models.chat import SessionSnapshot as SessionSnapshot
from app.models.courses import CourseCatalog, CourseId
from app.models.events import CandidateEvent, EventEdit, IcsFile, NothingToExport, ReviewRow
from app.models.materials import DocumentMeta
from app.models.planning import (
    ConstraintChanges,
    CourseDetails,
    Interpretation,
    PlanResponse,
    Schedule,
    ScheduleEdit,
    SectionGroup,
    SolveProblem,
)
from app.models.traces import TraceDetail, TraceStats
from app.models.workload import WeekLoad
from app.router import route_message
from app.state import SessionState, load_state, save_state
from app.tools import (
    courses,
    deadlines,
    documents,
    export,
    ownership,
    planning,
    prereqs,
    review,
    schedule_edits,
    traces,
    uploads,
    workload,
)
from app.tracing import Trace, record_trace

OUT_OF_SCOPE = (
    "I can help you plan a Cornell CS schedule, answer questions about your courses and their "
    "syllabi, and put deadlines in your calendar."
)

_SESSION_ID = TypeAdapter(SessionId)
_COURSE_IDS: TypeAdapter[list[str]] = TypeAdapter(list[CourseId])
MAX_EQUIVALENT_CHARS = 200
MAX_EQUIVALENTS = 30
MAX_DEADLINE_NAME = 100
MAX_DEADLINE_NOTE = 300


@contextmanager
def _request(action: str, session_id: str) -> Iterator[tuple[Trace, SessionState]]:
    """Trace the call, load the state, and save it if nothing went wrong."""
    trace = Trace(session_id=session_id, action=action)
    try:
        with top_level(trace):
            try:
                _SESSION_ID.validate_python(session_id)
            except ValidationError as exc:
                raise UserFacingError("This session isn't valid. Reload the page.") from exc
            state = load_state(session_id)
            yield trace, state
            save_state(state)
    finally:
        record_trace(trace)


# --- Chat --------------------------------------------------------------------------------------


def handle_message(session_id: str, text: str) -> ChatResponse:
    """Route one chat message to the right agent."""
    try:
        text = ChatInput(session_id=session_id, text=text).text
    except ValidationError:
        return _error(f"Please send a message of 1 to {MAX_MESSAGE_CHARS} characters.")

    trace_id = ""
    try:
        with _request("handle_message", session_id) as (trace, state):
            trace_id = trace.trace_id
            decision = route_message(text, state, trace=trace)
            trace.intent = decision.intent
            state.pending = decision.pending
            response = _dispatch(decision, state, trace)
            _remember_topic(decision, state)
            state.append_turn(user=text, assistant=response.reply)
            memory.summarize_if_needed(state, trace=trace)
    except UserFacingError as exc:
        return _error(str(exc), trace_id)
    return response


def _error(message: str, trace_id: str = "") -> ChatResponse:
    return ChatResponse(trace_id=trace_id, intent="out_of_scope", reply=message, error=True)


def _remember_topic(decision: RouteDecision, state: SessionState) -> None:
    """So that a later "when is it due?" has something to refer to."""
    if len(decision.details.course_ids) == 1:
        state.current_course = decision.details.course_ids[0]
    if decision.details.assignment:
        state.current_assignment = decision.details.assignment


def _dispatch(decision: RouteDecision, state: SessionState, trace: Trace) -> ChatResponse:
    response = ChatResponse(trace_id=trace.trace_id, intent=decision.intent, reply="")
    if question := decision.clarifying_question:
        return response.model_copy(update={"reply": question, "clarifying_question": question})

    match decision.intent:
        case "plan_schedule":
            trace.agent = "planner"
            state.interpretation = planner.interpret(decision.message, state, trace=trace)
            return response.model_copy(
                update={
                    "reply": planner.describe(state.interpretation),
                    "interpretation": state.interpretation,
                }
            )
        case "refine_schedule":
            trace.agent = "planner"
            refinement = planner.refine(decision, state, trace=trace)
            if refinement.offer:  # BR-28: a short yes to this question runs the replacement
                state.pending = refinement.offer
            # A change that found no schedule leaves the student's limits and options as they were.
            if refinement.changed and refinement.result:
                state.interpretation = refinement.interpretation
                state.candidates = refinement.result.schedules
            return response.model_copy(
                update={
                    "reply": refinement.reply,
                    "interpretation": state.interpretation,
                    "schedules": state.candidates if refinement.changed else [],
                }
            )
        case "ask_course_info" if decision.details.scope == "catalog":
            trace.agent = "planner"
            reply = planner.answer_catalog(decision, state, trace=trace)
            return response.model_copy(update={"reply": reply})
        case "ask_course_info" | "ask_deadline" | "export_calendar":
            return materials.run(decision, state, trace=trace)
        case "out_of_scope":
            return response.model_copy(update={"reply": OUT_OF_SCOPE})


# --- Buttons -----------------------------------------------------------------------------------


# --- Accounts ----------------------------------------------------------------------------------


def sign_up(username: str, password: str, confirm: str, session_id: str | None = None) -> Account:
    """A new account, with a session of its own, or the guest session given. Raises
    UserFacingError if it can't be made."""
    if session_id is not None:
        try:
            _SESSION_ID.validate_python(session_id)
        except ValidationError as exc:
            raise UserFacingError("This session isn't valid. Reload the page.") from exc
    return _account("sign_up", lambda: accounts.sign_up(username, password, confirm, session_id))


def sign_in(username: str, password: str) -> Account:
    """The account, if the password matches. Raises UserFacingError otherwise."""
    return _account("sign_in", lambda: accounts.sign_in(username, password))


def _account(action: str, call: Callable[[], Account]) -> Account:
    # Traced without the username: a trace may be read by developers, the name is personal.
    trace = Trace(session_id="accounts", action=action)
    try:
        with top_level(trace):
            return call()
    finally:
        record_trace(trace)


def conversation(session_id: str) -> list[tuple[str, str]]:
    """The recent turns, (student, assistant), to show again after signing in."""
    with _request("conversation", session_id) as (_, state):
        return [(turn.user, turn.assistant) for turn in state.turns]


def week_ahead(session_id: str, today: date | None = None) -> WeekLoad:
    """The next seven days of the kept courses' deadlines: how heavy, and what to start first."""
    with _request("week_ahead", session_id) as (_, state):
        return workload.week_for(session_id, state.active_course_ids, today)


# --- Traces (FR-TRC-02) -------------------------------------------------------------------------


NOT_AVAILABLE = "This page isn't available."


def developer_mode() -> bool:
    """Whether the team's trace viewer is on (DEC-46). Students never see it."""
    return get_settings().developer_mode


def list_traces(session_id: str, *, page_loads: bool = False) -> list[TraceDetail]:
    """The newest traces of every session on this computer, in developer mode only: checked here,
    not just hidden in the UI (NFR-SEC-08). Reading them is not traced, so the viewer doesn't fill
    its own list."""
    if not developer_mode():
        raise UserFacingError(NOT_AVAILABLE)
    try:
        _SESSION_ID.validate_python(session_id)
    except ValidationError as exc:
        raise UserFacingError("This session isn't valid. Reload the page.") from exc
    try:
        return traces.recent(None, page_loads=page_loads)
    except Exception as exc:
        raise UserFacingError("Can't read the traces right now.") from exc


def trace_stats(shown: list[TraceDetail]) -> TraceStats:
    return traces.summary(shown)


def get_session(session_id: str) -> SessionSnapshot:
    """What the sidebar shows when a page loads."""
    with _request("get_session", session_id) as (_, state):
        return state.snapshot()


def list_courses(session_id: str) -> CourseCatalog:
    """The term, and what the completed-courses list offers."""
    with _request("list_courses", session_id):
        return courses.completed_course_choices()


def course_details(session_id: str, course_ids: list[str]) -> list[CourseDetails]:
    """Titles and prerequisites of courses in this term, for this student's record."""
    with _request("course_details", session_id) as (_, state):
        return prereqs.details(course_ids, state.completed_courses, state.reported_equivalents)


def set_completed_courses(
    session_id: str, completed: list[str], reported_equivalents: list[str]
) -> SessionSnapshot:
    """The sidebar's completed courses, and free-text equivalents that are never verified."""
    with _request("set_completed_courses", session_id) as (_, state):
        try:
            completed = _COURSE_IDS.validate_python(completed)
        except ValidationError as exc:
            raise UserFacingError("One of those course codes isn't valid.") from exc
        if len(completed) > 100 or len(reported_equivalents) > MAX_EQUIVALENTS:
            raise UserFacingError("That's too many courses.")
        if any(len(entry) > MAX_EQUIVALENT_CHARS for entry in reported_equivalents):
            raise UserFacingError(f"Keep each entry under {MAX_EQUIVALENT_CHARS} characters.")
        state.completed_courses = list(dict.fromkeys(completed))
        state.reported_equivalents = [e.strip() for e in reported_equivalents if e.strip()]
        return state.snapshot()


def _solve(
    state: SessionState, interpretation: Interpretation, changes: ConstraintChanges, trace: Trace
) -> PlanResponse:
    trace.agent = "planner"
    context = state.context().model_copy(update={"interpretation": interpretation})
    with trace.span("solve_with_checks") as span:
        try:
            result = planning.solve_with_checks(interpretation, changes, context)
        except ToolFailure as failure:
            span.set(rejected=failure.rejected)
            raise
        span.set(kind=result.kind, count=len(result.schedules), rejected=result.rejected)
    if result.schedules:
        state.candidates = result.schedules
    return PlanResponse(
        trace_id=trace.trace_id,
        reply=planner.explain(result),
        result=result,
        interpretation=interpretation,
    )


def _require_courses(*groups: list[str]) -> None:
    for course_id in dict.fromkeys(c for group in groups for c in group):
        ownership.require_catalog_course(course_id)


def solve_confirmed(session_id: str, interpretation: Interpretation) -> PlanResponse:
    """The "Find schedules" button, with the student's edited interpretation."""
    with _request("solve_confirmed", session_id) as (trace, state):
        _require_courses(
            interpretation.inclusions,
            [c.course_id for s in interpretation.topic_sets for c in s.courses],
        )
        response = _solve(state, interpretation, ConstraintChanges(), trace)
        state.interpretation = interpretation
        return response


def apply_changes(session_id: str, changes: ConstraintChanges) -> PlanResponse:
    """The pin, exclude and credit-range controls."""
    with _request("apply_changes", session_id) as (trace, state):
        if state.interpretation is None:
            raise ToolFailure("missing_info", "Describe the schedule you want first.")
        _require_courses(changes.pin, changes.exclude)
        updated = planning.apply_changes(state.interpretation, changes)
        response = _solve(state, updated, changes, trace)
        if response.result.schedules:
            state.interpretation = updated
        return response


def keep_schedule(session_id: str, label: str) -> SessionSnapshot:
    """Make a proposed schedule the active one. Its courses become the materials agent's."""
    with _request("keep_schedule", session_id) as (_, state):
        chosen = next((s for s in state.candidates if s.label == label), None)
        if chosen is None:
            raise UserFacingError("That schedule is no longer available. Find schedules again.")
        state.active_schedule = chosen
        return state.snapshot()


# --- Editing the kept schedule (FR-SEL-04, U3 BR-30 to BR-35) ---------------------------------


def add_course(session_id: str, course_id: str, sections: list[str] | None = None) -> ScheduleEdit:
    """Add a catalog course to the kept schedule, or switch the sections of one already there.
    The checker decides; a refused edit changes nothing (BR-30, BR-31)."""
    with _request("add_course", session_id) as (trace, state):
        course = ownership.require_catalog_course(course_id)
        kept = _kept(state)
        asked = _edited_request(state, ConstraintChanges(pin=[course.course_id]))
        with trace.span("add_course", course_id=course.course_id, asked=sections) as span:
            edit = schedule_edits.add(kept, course, sections, _problem_for(state, asked))
            span.set(**_edit_result(edit))
        if edit.refused is None:
            state.active_schedule, state.interpretation = edit.schedule, asked
        return edit


def remove_course(session_id: str, course_id: str) -> ScheduleEdit:
    """Take a course out of the kept schedule. Its syllabi and deadlines are hidden, not deleted
    (BR-33, DEC-51)."""
    with _request("remove_course", session_id) as (trace, state):
        kept = _kept(state)
        if course_id not in kept.course_ids:
            raise UserFacingError("That course isn't in your schedule.")
        asked = _edited_request(state, ConstraintChanges(exclude=[course_id]))
        with trace.span("remove_course", course_id=course_id) as span:
            edit = schedule_edits.remove(kept, course_id, _problem_for(state, asked))
            span.set(**_edit_result(edit))
        if edit.refused is None:
            state.active_schedule, state.interpretation = edit.schedule, asked
        return edit


def course_groups(session_id: str, course_id: str) -> list[SectionGroup]:
    """The section choices for a course, with what each clashes with in the kept schedule."""
    with _request("course_groups", session_id) as (_, state):
        course = ownership.require_catalog_course(course_id)
        return schedule_edits.groups(course, _kept(state))


def _kept(state: SessionState) -> Schedule:
    if state.active_schedule is None or state.interpretation is None:
        raise UserFacingError("Keep a schedule first. Then you can add or remove its courses.")
    return state.active_schedule


def _edited_request(state: SessionState, changes: ConstraintChanges) -> Interpretation:
    """The request with the edit in it: an added course is pinned, a removed one excluded, so later
    solves keep the edit (BR-35, BR-12). The edit is checked against this request."""
    assert state.interpretation is not None  # _kept checked it
    return planning.apply_changes(state.interpretation, changes)


def _problem_for(state: SessionState, asked: Interpretation) -> SolveProblem:
    return schedule_edits.problem(asked, state.completed_courses, state.reported_equivalents)


def _edit_result(edit: ScheduleEdit) -> dict[str, object]:
    """For the trace: what happened, never the student's other data."""
    return {
        "refused": edit.refused is not None,
        "sections": [s.section_id for s in edit.schedule.sections],
        "warnings": len(edit.schedule.warnings),
        "no_longer_met": len(edit.schedule.no_longer_met),
    }


# --- Course documents and deadlines ------------------------------------------------------------


def upload_document(session_id: str, course_id: str, filename: str, data: bytes) -> DocumentMeta:
    """Check and index a PDF for a course in the kept schedule. `already_uploaded` is set if this
    exact file was there before."""
    with _request("upload_document", session_id) as (trace, state):
        if course_id not in state.active_course_ids:
            raise UserFacingError(
                f"Keep a schedule that contains {_shown(course_id)} first, then upload its "
                "syllabus."
            )
        # The log says what was wrong with a file, never what was in it (BR-02).
        with trace.span("upload", course_id=course_id, size=len(data)) as span:
            try:
                pdf = uploads.validate(filename, data)
                span.set(pages=pdf.page_count)
                document = documents.ingest(session_id, course_id, pdf)
            except UploadRejected as exc:
                span.set(rejected=exc.reason)
                raise
            span.set(document_id=document.document_id, repeated=document.already_uploaded)
        return document


def _shown(course_id: str) -> str:
    """A course code that is safe to repeat in a message."""
    try:
        return _COURSE_IDS.validate_python([course_id])[0]
    except ValidationError:
        return "this course"


def list_documents(session_id: str) -> list[DocumentMeta]:
    """The session's documents for its current courses, newest first."""
    with _request("list_documents", session_id) as (_, state):
        return documents.uploaded(session_id, state.active_course_ids)


def open_deadline_review(session_id: str, document_id: str) -> list[ReviewRow]:
    """A document's deadlines. The first call finds them with the model, which takes a while."""
    with _request("open_deadline_review", session_id) as (trace, state):
        document = ownership.require_document(state.context(), document_id)
        deadlines.extract(document_id, session_id, trace=trace)
        return review.document_rows(session_id, document_id, document.course_id)


def update_event(session_id: str, event_id: str, edit: EventEdit) -> ReviewRow:
    """Change, confirm or pick a deadline. Other rows can change too, so reload the review."""
    with _request("update_event", session_id) as (_, state):
        event = ownership.require_event(state.context(), event_id)
        return review.update(session_id, event, edit)


def set_anchor_override(session_id: str, course_id: str, anchor: date) -> list[ReviewRow]:
    """Set the course's week-one date, and work out its unconfirmed deadlines again."""
    with _request("set_anchor_override", session_id) as (_, state):
        ownership.require_active_course(state.context(), course_id)
        return review.override_anchor(session_id, course_id, anchor)


def add_deadline(
    session_id: str, course_id: str, name: str, when: datetime | date, note: str = ""
) -> ReviewRow:
    """A deadline the student adds for a course of the kept schedule, such as a new quiz."""
    name, note = " ".join(name.split()), " ".join(note.split())
    if not 1 <= len(name) <= MAX_DEADLINE_NAME:
        raise UserFacingError(f"Give the deadline a name of 1 to {MAX_DEADLINE_NAME} characters.")
    if len(note) > MAX_DEADLINE_NOTE:
        raise UserFacingError(f"Keep the note under {MAX_DEADLINE_NOTE} characters.")
    with _request("add_deadline", session_id) as (_, state):
        ownership.require_active_course(state.context(), course_id)
        return review.add(session_id, course_id, name, when, note)


def own_deadlines(session_id: str) -> list[ReviewRow]:
    """The deadlines the student added for the kept courses."""
    with _request("own_deadlines", session_id) as (_, state):
        return review.own_rows(session_id, state.active_course_ids)


def remove_deadline(session_id: str, event_id: str, reason: str = "") -> None:
    """Take a deadline off the review, the calendar file and the week ahead. It can be restored."""
    reason = " ".join(reason.split())[:MAX_DEADLINE_NOTE]
    with _request("remove_deadline", session_id) as (_, state):
        event = ownership.require_event(state.context(), event_id)
        review.remove(session_id, event, reason)


def restore_deadline(session_id: str, event_id: str) -> None:
    with _request("restore_deadline", session_id) as (_, state):
        event = ownership.require_event(state.context(), event_id)
        review.restore(session_id, event)


def removed_deadlines(session_id: str) -> list[CandidateEvent]:
    with _request("removed_deadlines", session_id) as (_, state):
        return review.removed(session_id, state.active_course_ids)


def export_calendar(session_id: str) -> IcsFile | NothingToExport:
    """The confirmed deadlines of the current courses, as an .ics file."""
    with _request("export_calendar", session_id) as (_, state):
        return export.build(session_id, state.active_course_ids)
