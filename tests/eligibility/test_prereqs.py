"""Three-valued eligibility: ELG-01 to ELG-06 (US-04, NFR-TEST-05(c))."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.models.agent import AgentContext, ToolFailure
from app.models.derived import PrereqRecord, PrereqRule, RecordStatus
from app.tools import prereqs
from app.tools.prereqs import CheckPrereqsInput, PrereqStatus, check_prereqs, rule_text
from tests import strategies
from tests.eligibility.build import Term, course, needs, trusted, uncertain

MET, UNMET, CONFIRM = PrereqStatus.MET, PrereqStatus.UNMET, PrereqStatus.NEEDS_CONFIRMATION


def leaf(course_id, op="course"):
    return PrereqRule(op=op, course=course_id)


def check(course_id, completed=(), equivalents=()):
    context = AgentContext(
        session_id="t", completed_courses=list(completed), reported_equivalents=list(equivalents)
    )
    return check_prereqs(CheckPrereqsInput(course_id=course_id), context)


# CS 4780 in the fixture catalog asks for "CS 2110 or equivalent, and MATH 1920".
@pytest.mark.parametrize(
    "completed, equivalents, status, reason",
    [
        (["CS 2110", "MATH 1920"], [], MET, "CS 2110 completed; MATH 1920 completed"),
        (["MATH 1920"], [], UNMET, "CS 2110 not completed; MATH 1920 completed"),
        (
            ["MATH 1920"], ["AP CS covers cs2110"], CONFIRM,
            "unverified equivalent to CS 2110; MATH 1920 completed",
        ),
        # MATH 1920 has no "or equivalent" in the catalog, so a report does not help.
        (["CS 2110"], ["Calc 3 is MATH 1920"], UNMET, "CS 2110 completed; MATH 1920 not completed"),
        ([], ["something like CS 2110"], UNMET, None),
    ],
)  # fmt: skip
def test_a_trusted_rule(completed, equivalents, status, reason):
    result = check("CS 4780", completed, equivalents)
    assert result.status is status
    assert result.source_text == "CS 2110 or equivalent, and MATH 1920"
    assert result.rule_text == "(CS 2110 or equivalent) and MATH 1920"
    if reason:
        assert result.reason == reason


def test_or_gives_only_the_parts_that_decided_it(monkeypatch):
    rule = PrereqRule(op="or", children=[leaf("CS 1110"), leaf("CS 1112"), leaf("CS 2110")])
    Term(monkeypatch, course("CS 3110"), records=[trusted("CS 3110", rule)])
    assert check("CS 3110", ["CS 1112"]).reason == "CS 1112 completed"
    nothing = check("CS 3110")
    assert nothing.status is UNMET and nothing.reason.count("not completed") == 3


def test_none_uncertain_and_missing(monkeypatch):
    Term(
        monkeypatch, course("CS 1110"), course("CS 4782"), course("CS 4999"),
        records=[uncertain("CS 4782"), PrereqRecord(course_id="CS 4999", status="missing")],
    )  # fmt: skip
    assert (check("CS 1110").status, check("CS 1110").reason) == (MET, "no prerequisites listed")
    unsure = check("CS 4782")
    assert unsure.status is CONFIRM and unsure.source_text == "Ask the instructor"
    assert unsure.reason == "wording not expressible: 'instructor'"
    assert check("CS 4999").status is CONFIRM
    assert check("CS 4999").reason == "prerequisite data not provided by the catalog"


def test_an_uncertain_rule_is_never_shown_as_fact():
    result = check("CS 4782")  # its record in the fixture catalog is uncertain, with a rule
    assert result.rule_text == "unverified: CS 4780"
    assert result.source_text == "CS 4780 or permission of instructor"


def test_an_unknown_course_is_refused():
    with pytest.raises(ToolFailure, match="CS 9999"):
        check("CS 9999")


@pytest.mark.parametrize("lister", ["CS 4820", "CS 5820"])  # either one may list the other
def test_no_prerequisites_but_the_twin_has_some(monkeypatch, lister):  # ELG-04, DEC-37
    other = {"CS 4820": "CS 5820", "CS 5820": "CS 4820"}[lister]
    Term(
        monkeypatch, course(lister, cross_listings=[other]), course(other),
        records=[needs("CS 4820", "CS 2800", "CS 3110")],
    )  # fmt: skip
    for completed in ([], ["CS 2800", "CS 3110"]):
        result = check("CS 5820", completed)
        assert result.status is CONFIRM
        assert result.source_text == result.rule_text == "CS 2800 and CS 3110"
        assert result.reason == (
            "CS 5820 lists no prerequisites, but it is cross-listed with CS 4820, which does"
        )


def test_a_twin_without_text_or_outside_the_catalog_changes_nothing(monkeypatch):
    Term(
        monkeypatch, course("CS 1710", cross_listings=["PSYCH 1200", "CS 1720"]), course("CS 1720")
    )
    assert check("CS 1710").status is MET


@pytest.mark.parametrize("op", ["course", "course_or_equiv"])
def test_completing_a_twin_needs_confirmation(monkeypatch, op):  # ELG-05, DEC-39
    Term(
        monkeypatch, course("CS 4787"), course("CS 3780", cross_listings=["CS 5780"]),
        records=[trusted("CS 4787", leaf("CS 3780", op))],
    )  # fmt: skip
    result = check("CS 4787", ["CS 5780"])
    assert result.status is CONFIRM
    assert result.reason == "CS 5780 completed, which is cross-listed with CS 3780"
    assert check("CS 4787", ["CS 5780", "CS 3780"]).status is MET


# --- Properties


completed_lists = st.lists(strategies.course_ids, unique=True, max_size=8)
reports = st.lists(strategies.course_ids.map(lambda c: f"like {c}"), max_size=3)


@st.composite
def catalogs(draw):
    """Courses that may be cross-listed, each with any kind of record."""
    codes = draw(st.lists(strategies.course_ids, unique=True, min_size=1, max_size=6))
    others = st.lists(strategies.course_ids, unique=True, max_size=2)
    courses = [course(c, cross_listings=[o for o in draw(others) if o != c]) for c in codes]
    records = {
        c: draw(strategies.prereq_records).model_copy(update={"course_id": c}) for c in codes
    }
    return courses, records


def evaluate(catalog, completed, equivalents=()):
    courses, records = catalog
    with pytest.MonkeyPatch.context() as patch:
        Term(patch, *courses, records=list(records.values()))
        return prereqs.evaluate_all(courses, completed, list(equivalents))


@given(catalogs(), completed_lists, completed_lists, reports)
def test_more_courses_never_take_met_away(catalog, completed, more, equivalents):  # ELG-06
    before = evaluate(catalog, completed, equivalents)
    after = evaluate(catalog, completed + more, equivalents)
    order = [UNMET, CONFIRM, MET]
    for course_id in before:
        assert order.index(after[course_id].status) >= order.index(before[course_id].status)


@given(catalogs(), completed_lists, reports)
def test_met_needs_evidence(catalog, completed, equivalents):  # ELG-01 to ELG-05
    courses, records = catalog
    results = evaluate(catalog, completed, equivalents)
    without_reports = evaluate(catalog, completed)
    for c in courses:
        record, result = records[c.course_id], results[c.course_id]
        twins = {o.course_id for o in courses if c.course_id in o.cross_listings}
        twins |= set(c.cross_listings) & set(records)
        twins_have_text = any(
            records[t].status in (RecordStatus.TRUSTED, RecordStatus.UNCERTAIN) for t in twins
        )
        if record.status is RecordStatus.NONE:
            assert result.status is (CONFIRM if twins_have_text else MET)
        elif record.status is not RecordStatus.TRUSTED:
            assert result.status is CONFIRM
        else:
            # Plain two-valued logic over completed courses alone decides "met". Twins and
            # reported equivalents can never add to it.
            assert (result.status is MET) == _plain(record.rule, set(completed))
        assert (result.status is MET) == (without_reports[c.course_id].status is MET)


def _plain(rule, completed):
    if rule.course:
        return rule.course in completed
    return (all if rule.op == "and" else any)(_plain(c, completed) for c in rule.children)


@given(strategies.rules)
def test_rule_text_names_every_course(rule):
    assert all(c in rule_text(rule) for c in rule.courses())
