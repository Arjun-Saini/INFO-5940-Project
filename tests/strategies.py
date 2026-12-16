"""Shared Hypothesis generators for domain objects (PBT-07)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from hypothesis import strategies as st

from app.models.accounts import Account
from app.models.chat import ClarifyOption, PendingClarification, RouteDecision, RouteDetails
from app.models.courses import DAYS, Course, Meeting, Section
from app.models.derived import DerivedRecordEnvelope, PrereqRecord, PrereqRule, RecordStatus
from app.models.events import CandidateEvent, EventAudit, EventEdit, EventStatus, ReviewRow
from app.models.materials import Citation, DocumentMeta
from app.models.planning import (
    ConstraintChanges,
    CreditRange,
    HardConstraints,
    Interpretation,
    Schedule,
    ScheduleEdit,
    SectionGroup,
    SoftPreferences,
    TopicCourse,
    TopicSet,
)
from app.models.traces import TraceDetail, TraceSpan, TraceStats, TraceSummary
from app.models.workload import WeekItem, WeekLoad
from app.state import SessionState, Turn
from app.tools.dates import NEW_YORK
from tests.fakes.catalog import all_courses
from tests.fakes.planning import canned

course_ids = st.sampled_from(sorted(all_courses()))
section_ids = st.sampled_from(
    sorted(s.section_id for c in all_courses().values() for s in c.sections)
)
days = st.lists(st.sampled_from(DAYS), unique=True, max_size=4)
class_times = st.builds(
    time, hour=st.integers(8, 21), minute=st.sampled_from([0, 5, 10, 25, 30, 55])
)
credit_ranges = st.lists(st.integers(1, 30), min_size=2, max_size=2).map(
    lambda pair: CreditRange(min=min(pair), max=max(pair))
)
hard = st.builds(
    HardConstraints,
    no_days=days,
    earliest_start=st.none() | class_times,
    latest_end=st.none() | class_times,
    required_categories=st.lists(st.sampled_from(["CS core", "CS electives"]), unique=True),
)
soft = st.builds(
    SoftPreferences,
    free_days=days,
    credit_target=st.none() | st.integers(6, 20),
    low_workload=st.booleans(),
)


def _interpretation(hard, soft, credit_range, inclusions, exclusions):
    return Interpretation(
        hard=hard,
        soft=soft,
        credit_range=credit_range,
        inclusions=inclusions,
        exclusions=[c for c in exclusions if c not in inclusions],
    )


_courses = st.lists(course_ids, unique=True, max_size=4)
interpretations = st.builds(_interpretation, hard, soft, credit_ranges, _courses, _courses)


def _changes(pin, exclude, **rest):
    return ConstraintChanges(pin=pin, exclude=[c for c in exclude if c not in pin], **rest)


changes = st.builds(
    _changes,
    pin=_courses,
    exclude=_courses,
    add_hard=st.none() | hard,
    add_soft=st.none() | soft,
    remove=st.lists(
        st.sampled_from(["no_days", "earliest_start", "latest_end", "free_days", "low_workload"]),
        unique=True,
    ),
    replace_sections=st.lists(section_ids, unique=True, max_size=3),
    set_credit_range=st.none() | credit_ranges,
)

text = st.text(min_size=1, max_size=60).filter(lambda t: t.strip())
details = st.builds(
    RouteDetails,
    course_ids=_courses,
    section_ids=st.lists(section_ids, unique=True, max_size=2),
    assignment=st.none() | st.sampled_from(["Homework 3", "Prelim 1"]),
    scope=st.sampled_from(["catalog", "materials"]),
)
intents = st.sampled_from(["plan_schedule", "refine_schedule", "ask_course_info", "ask_deadline"])
pending = st.builds(
    PendingClarification,
    original_text=text,
    intent=intents,
    details=details,
    options=st.lists(
        st.builds(ClarifyOption, label=text, section_id=section_ids), min_size=2, max_size=4
    ),
)
decisions = st.builds(
    RouteDecision,
    intent=intents,
    details=details,
    confidence=st.floats(0, 1),
    clarifying_question=st.none() | text,
    pending=st.none() | pending,
    message=text,
)
states = st.builds(
    SessionState,
    session_id=st.from_regex(r"[A-Za-z0-9-]{1,64}", fullmatch=True),
    completed_courses=_courses,
    reported_equivalents=st.lists(text, max_size=3),
    interpretation=st.none() | interpretations,
    candidates=st.sampled_from([[], canned()]),
    active_schedule=st.none() | st.sampled_from(canned()),
    current_course=st.none() | course_ids,
    current_assignment=st.none() | text,
    pending=st.none() | pending,
    summary=st.text(max_size=100),
    turns=st.lists(st.builds(Turn, user=text, assistant=text), max_size=4),
)

# --- Prerequisites

leaves = st.builds(PrereqRule, op=st.sampled_from(["course", "course_or_equiv"]), course=course_ids)
rules = st.recursive(
    leaves,
    lambda children: st.builds(
        PrereqRule,
        op=st.sampled_from(["and", "or"]),
        children=st.lists(children, min_size=2, max_size=3),
    ).filter(lambda rule: rule.depth() <= 5),
    max_leaves=12,
)
scores = st.floats(0, 1)
_checks = st.lists(text, min_size=1, max_size=3)
prereq_records = st.one_of(
    st.builds(
        PrereqRecord,
        course_id=course_ids,
        status=st.sampled_from([RecordStatus.NONE, RecordStatus.MISSING]),
        source_text=st.text(max_size=30),
    ),
    st.builds(
        PrereqRecord,
        course_id=course_ids,
        status=st.just(RecordStatus.TRUSTED),
        rule=rules,
        source_text=text,
        model_score=scores,
        failed_checks=st.just([]),
    ),
    st.builds(
        PrereqRecord,
        course_id=course_ids,
        status=st.just(RecordStatus.UNCERTAIN),
        rule=st.none() | rules,
        source_text=text,
        model_score=st.none() | scores,
        failed_checks=_checks,
    ),
)
envelopes = st.builds(
    DerivedRecordEnvelope[PrereqRecord],
    input_hash=st.from_regex(r"[0-9a-f]{64}", fullmatch=True),
    model=st.just("qwen3:8b"),
    prompt_version=st.just("v1"),
    created_at=st.datetimes(timezones=st.just(UTC)),
    payload=prereq_records,
)


# --- Prerequisite text. The writer is separate from the parser on purpose: each checks the other.


@st.composite
def stated_rules(draw) -> tuple[PrereqRule, str]:
    """A rule and catalog text that states it without ambiguity."""
    codes = draw(
        st.lists(
            st.from_regex(r"(CS|MATH|ENGRD) [1-7][0-9]{3}", fullmatch=True),
            unique=True, min_size=1, max_size=9,
        )
    )  # fmt: skip
    all_equivalent = draw(st.booleans())
    parts, text = [], ""
    while codes:
        size = draw(st.integers(1, min(4, len(codes))))
        group, codes = codes[:size], codes[size:]
        op = draw(st.sampled_from(["and", "or"])) if size > 1 else "or"
        own = not all_equivalent and op == "or" and draw(st.booleans())
        leaf = "course_or_equiv" if own or all_equivalent else "course"
        leaves = [PrereqRule(op=leaf, course=c) for c in group]
        parts.append(leaves[0] if size == 1 else PrereqRule(op=op, children=leaves))
        comma = draw(st.sampled_from(["", ","])) if op == "or" else ""
        written = f"{comma} {op} ".join(group) + (" or equivalent" if own else "")
        # ", and" may only come before a part with no "or" in it.
        separators = ["; "] + [", and "] * (size == 1 and not own)
        text += (draw(st.sampled_from(separators)) if text else "") + written
    text += draw(st.sampled_from(["; or equivalent", "; or equivalents"])) * all_equivalent
    rule = parts[0] if len(parts) == 1 else PrereqRule(op="and", children=parts)
    return rule, text + draw(st.sampled_from(["", "."]))


def _all_nodes(rule: PrereqRule) -> list[PrereqRule]:
    return [rule] + [n for child in rule.children for n in _all_nodes(child)]


@st.composite
def altered(draw, rule: PrereqRule) -> PrereqRule:
    """The rule with one mistake a model could make. It may still mean the same."""
    copy = rule.model_copy(deep=True)
    node = draw(st.sampled_from(_all_nodes(copy)))
    if not node.children:
        if draw(st.booleans()):
            node.op = "course" if node.op == "course_or_equiv" else "course_or_equiv"
        else:
            node.course = draw(st.sampled_from(["CS 9999", *copy.courses()]))
        return copy
    change = draw(st.sampled_from(["swap", "drop", "add"]))
    if change == "swap":
        node.op = "or" if node.op == "and" else "and"
    elif change == "add":
        node.children.append(PrereqRule(op="course", course="CS 9999"))
    elif len(node.children) > 2:
        node.children.pop(draw(st.integers(0, len(node.children) - 1)))
    else:
        kept = draw(st.sampled_from(node.children))
        node.op, node.course, node.children = kept.op, kept.course, kept.children
    return copy


# --- Small terms to schedule in: few enough courses to try every combination.

_TERM_CODES = ["CS 1110", "CS 2110", "CS 3110", "CS 4780", "CS 4820", "CS 5780", "MATH 2940"]
_HALVES = [(None, None), (date(2026, 8, 24), date(2026, 10, 9)), (date(2026, 10, 14), None),
           (date(2026, 10, 14), date(2026, 12, 7))]  # fmt: skip
_UNMET = PrereqRule(op="course", course="CS 9998")


@st.composite
def _sections(draw, course_id: str) -> list[Section]:
    found = []
    for group in range(1, draw(st.integers(1, 2)) + 1):
        components = draw(st.sampled_from([["LEC"], ["LEC"], ["LEC", "DIS"], ["IND"]]))
        for component in components:
            for _ in range(draw(st.integers(1, 2))):
                start, end = draw(st.sampled_from(_HALVES))
                hour = draw(st.integers(9, 11))
                length = draw(st.sampled_from([(0, 50), (1, 0), (1, 15)]))
                meeting = Meeting(
                    days=draw(st.sampled_from([["Mon", "Wed"], ["Tue", "Thu"], ["Wed"], ["Fri"]])),
                    start=time(hour),
                    end=time(hour + length[0], length[1]),
                )
                found.append(
                    Section(
                        section_id=f"{course_id}-{len(found) + 1:03d}",
                        course_id=course_id,
                        component=component,
                        enroll_group=group,
                        meetings=draw(st.sampled_from([[meeting]] * 5 + [[]])),
                        start_date=start,
                        end_date=end,
                    )
                )
    return found


@st.composite
def terms(draw) -> tuple[list[Course], dict[str, PrereqRecord]]:
    codes = sorted(
        draw(st.lists(st.sampled_from(_TERM_CODES), unique=True, min_size=3, max_size=6))
    )
    related = st.sampled_from([[]] * 5 + [[c] for c in _TERM_CODES])
    courses = [
        Course(
            course_id=c,
            title=c,
            credits_min=draw(st.sampled_from([1, 1.5, 3, 4])),
            credits_max=4,
            cross_listings=[o for o in draw(related) if o != c],
            forbidden_overlaps=[o for o in draw(related) if o != c],
            sections=draw(_sections(c)),
        )
        for c in codes
    ]
    records = {
        c: draw(
            st.sampled_from(
                [PrereqRecord(course_id=c, status=RecordStatus.NONE)] * 5
                + [
                    PrereqRecord(
                        course_id=c, status=RecordStatus.UNCERTAIN, source_text="?",
                        failed_checks=["unclear"],
                    ),
                    PrereqRecord(
                        course_id=c, status=RecordStatus.TRUSTED, source_text="CS 9998",
                        rule=_UNMET, model_score=0.9,
                    ),
                ]
            )
        )
        for c in codes
    }  # fmt: skip
    return courses, records


@st.composite
def requests_in(draw, courses: list[Course]) -> tuple[Interpretation, list[str]]:
    """A request about these courses, and what the student has completed."""
    codes = [c.course_id for c in courses]
    some = st.lists(st.sampled_from(codes), unique=True, max_size=2)
    # Mostly wide, so that most requests have a schedule and the choice between them is tested.
    low, high = draw(st.integers(1, 7)), draw(st.integers(7, 16))
    topic_sets = []
    for tag in draw(st.sampled_from([[], [], [], ["ml"], ["ml"], ["ml", "ai"]])):
        members = draw(st.lists(st.sampled_from(codes), unique=True, min_size=1, max_size=4))
        listed = [
            TopicCourse(course_id=c, title=c, confidence=0.9, uncertain=False,
                        selected=draw(st.sampled_from([True, True, True, False])))
            for c in members
        ]  # fmt: skip
        topic_sets.append(
            TopicSet(tag=tag, count=draw(st.sampled_from([1, 1, 1, 2])), courses=listed)
        )
    named = draw(st.just([]) | some)
    request = Interpretation(
        hard=HardConstraints(
            no_days=draw(st.sampled_from([[], [], [], ["Fri"], ["Wed"]])),
            earliest_start=draw(st.sampled_from([None, None, None, time(10)])),
            latest_end=draw(st.sampled_from([None, None, None, time(11)])),
        ),
        soft=SoftPreferences(
            free_days=draw(st.sampled_from([[], ["Fri"], ["Tue", "Wed"]])),
            credit_target=draw(st.sampled_from([None, None, 4, 9])),
        ),
        credit_range=CreditRange(min=low, max=high),
        topic_sets=topic_sets,
        inclusions=named,
        exclusions=[c for c in draw(some) if c not in named],
    )
    return request, draw(st.sampled_from([[], [], ["CS 1110"], ["CS 4780", "CS 2110"]]))


# --- Course materials and deadlines (U4)

anchors = st.dates(date(2026, 8, 20), date(2027, 2, 1))
clock_times = st.times().map(lambda t: t.replace(second=0, microsecond=0))
calendar_days = st.dates(date(2026, 1, 1), date(2026, 12, 31))


def clock_styles(at: time) -> list[str]:
    hour, half = at.hour % 12 or 12, "PM" if at.hour >= 12 else "AM"
    styles = [
        f"{hour}:{at:%M} {half}", f"{hour}:{at:%M}{half.lower()}",
        f"{hour}:{at:%M} {half[0].lower()}.m.",
    ]  # fmt: skip
    if at.hour >= 13:
        styles.append(f"{at:%H:%M}")
    return styles


def day_styles(day: date) -> list[str]:
    bare = [f"{day:%B} {day.day}", f"{day:%b} {day.day}", f"{day:%b}. {day.day}"]
    styles = [*bare, f"{day.month}/{day.day}", f"{day:%B} {day.day}, {day.year}"]
    return styles + [f"{weekday}, {b}" for b in bare for weekday in (f"{day:%A}", f"{day:%a}")]


written_times = clock_times.flatmap(
    lambda at: st.tuples(st.just(at), st.sampled_from(clock_styles(at)))
)
written_days = calendar_days.flatmap(
    lambda day: st.tuples(st.just(day), st.sampled_from(day_styles(day)))
)

words = st.text("abcdefghij KLMNO0123456789,.;:\"'()\\", min_size=1, max_size=40).filter(str.strip)
due_dates = st.one_of(
    calendar_days,
    st.builds(datetime.combine, calendar_days, clock_times, tzinfo=st.just(NEW_YORK)),
)
statuses = st.sampled_from(EventStatus)


@st.composite
def events(draw, status=statuses) -> CandidateEvent:
    """Any event the database accepts: a confirmed one has a date, a TBD one has none."""
    state = draw(status)
    value = None if state is EventStatus.TBD else draw(due_dates)
    return CandidateEvent(
        event_id=f"doc-{draw(st.uuids()).hex[:16]}-e{draw(st.integers(1, 99))}",
        document_id="doc-1",
        course_id=draw(course_ids),
        assignment=draw(words),
        original_wording=draw(words),
        interpreted=value,
        all_day=value is not None and not isinstance(value, datetime),
        source_chunk_id="doc-1-p5-1",
        status=state,
        anchor_source=draw(st.sampled_from([None, "override", "term_start", "derived"])),
    )


citations = st.builds(
    Citation, label=st.just(""), chunk_id=words, document=words, section=st.none() | words,
    pages=st.sampled_from(["3", "3-4"]), text=words,
)  # fmt: skip
review_rows = st.builds(
    ReviewRow, event=events(), source=citations, needs_attention=st.booleans(),
    conflicts_with=st.lists(words, max_size=3),
)  # fmt: skip
event_edits = st.one_of(
    st.builds(EventEdit, action=st.just("edit"), interpreted=due_dates),
    st.builds(EventEdit, action=st.sampled_from(["confirm", "pick"])),
)
audits = st.builds(
    EventAudit, id=st.integers(1), event_id=words,
    at=st.datetimes(timezones=st.just(UTC)),
    before=st.dictionaries(words, st.none() | words | st.booleans(), max_size=4),
    after=st.dictionaries(words, st.none() | words | st.booleans(), max_size=4),
)  # fmt: skip
documents = st.builds(
    DocumentMeta, document_id=words, course_id=course_ids, filename=words,
    page_count=st.integers(1, 100), uploaded_at=st.datetimes(timezones=st.just(UTC)),
    deadlines_extracted=st.booleans(), already_uploaded=st.booleans(),
)  # fmt: skip


# --- Added 2026-12-16 (direct edits code plan, step 6): accounts, week ahead, traces


_own_statuses = st.sampled_from([EventStatus.CONFIRMED, EventStatus.REMOVED])


@st.composite
def student_events(draw, status=_own_statuses):
    """A deadline the student added: no document and no source chunk (BR-48)."""
    value = draw(due_dates)
    return CandidateEvent(
        event_id=f"own-{draw(st.uuids()).hex[:16]}", document_id=None,
        course_id=draw(course_ids), assignment=draw(words), original_wording=draw(words),
        interpreted=value, all_day=not isinstance(value, datetime), source_chunk_id=None,
        status=draw(status), origin="student", note=draw(st.just("") | words),
    )  # fmt: skip


session_ids = st.from_regex(r"[A-Za-z0-9-]{1,64}", fullmatch=True)
usernames = st.from_regex(r"[a-z0-9][a-z0-9._-]{2,31}", fullmatch=True)
accounts = st.builds(Account, username=usernames, session_id=session_ids)

kinds = st.sampled_from(["exam", "project", "homework", "quiz", "other"])
week_items = st.builds(
    WeekItem, event_id=words, course_id=course_ids, assignment=words, kind=kinds,
    due=calendar_days, due_text=words, start_by=calendar_days, confirmed=st.booleans(),
)  # fmt: skip
week_loads = st.builds(
    WeekLoad, level=st.sampled_from(["none", "light", "normal", "heavy"]), start=calendar_days,
    end=calendar_days, items=st.lists(week_items, max_size=4),
    exams=st.lists(week_items, max_size=2), weight=st.integers(0, 40),
    undated=st.integers(0, 9), unconfirmed=st.integers(0, 9),
)  # fmt: skip

_ms = st.integers(0, 600_000)
_values = st.none() | words | st.integers(-9, 9999) | st.booleans()
_attrs = st.dictionaries(words, _values, max_size=3)
trace_spans = st.builds(
    TraceSpan, name=words, kind=st.sampled_from(["step", "model", "tool"]), duration_ms=_ms,
    error=st.none() | words, attrs=_attrs,
)  # fmt: skip
_summary = dict(
    trace_id=words,
    session_id=session_ids,
    started_at=st.datetimes(timezones=st.just(UTC)),
    action=words,
    intent=st.none() | words,
    agent=st.none() | words,
    has_error=st.booleans(),
    latency_ms=_ms,
    tokens=st.integers(0, 100_000),
    tool_calls=st.integers(0, 20),
    tool_errors=st.integers(0, 20),
)
trace_summaries = st.builds(TraceSummary, **_summary)
trace_details = st.builds(
    TraceDetail, **_summary, error=st.none() | words, spans=st.lists(trace_spans, max_size=4)
)
trace_stats = st.builds(
    TraceStats, requests=st.integers(0, 500), errors=st.integers(0, 500),
    median_ms=st.none() | _ms, p95_ms=st.none() | _ms,
    tokens_per_request=st.none() | st.floats(0, 1e6, allow_nan=False),
    tool_calls=st.integers(0, 500), tool_errors=st.integers(0, 500),
    by_intent=st.dictionaries(words, st.integers(0, 99), max_size=4),
)  # fmt: skip


# --- Added 2026-12-16 (course edits code plan, step 6): edited schedules

catalog_courses = st.sampled_from(sorted(all_courses()))


@st.composite
def edited_schedules(draw) -> Schedule:
    """A kept schedule the student edited: some of its courses added, with warnings."""
    base = draw(st.sampled_from(canned()))
    return base.model_copy(
        update={
            "edited": True,
            "added": draw(st.lists(st.sampled_from(base.course_ids), unique=True, max_size=2)),
            "warnings": draw(st.lists(words, max_size=3)),
            "no_longer_met": draw(st.lists(words, max_size=3)),
        }
    )


section_groups = st.builds(
    SectionGroup, group=st.integers(1, 5),
    sections=catalog_courses.map(lambda c: all_courses()[c].sections[:1]),
    clashes_with=st.lists(course_ids, max_size=3),
)  # fmt: skip
schedule_edits = st.builds(ScheduleEdit, schedule=edited_schedules(), refused=st.none() | words)
edited_states = states.flatmap(
    lambda state: edited_schedules().map(
        lambda kept: state.model_copy(update={"active_schedule": kept})
    )
)
