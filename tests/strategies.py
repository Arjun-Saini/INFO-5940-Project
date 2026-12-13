"""Shared Hypothesis generators for domain objects (PBT-07)."""

from __future__ import annotations

from datetime import UTC, time

from hypothesis import strategies as st

from app.models.chat import ClarifyOption, PendingClarification, RouteDecision, RouteDetails
from app.models.courses import DAYS
from app.models.derived import DerivedRecordEnvelope, PrereqRecord, PrereqRule, RecordStatus
from app.models.planning import (
    ConstraintChanges,
    CreditRange,
    HardConstraints,
    Interpretation,
    SoftPreferences,
)
from app.state import SessionState, Turn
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
