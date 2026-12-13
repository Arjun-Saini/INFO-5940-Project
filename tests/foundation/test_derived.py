"""Prerequisite rules and records."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.db import derived_repo
from app.models.derived import (
    MAX_RULE_COURSES,
    MAX_RULE_DEPTH,
    DerivedRecordEnvelope,
    PrereqRecord,
    PrereqRule,
    RecordStatus,
)
from tests import strategies
from tests.fakes import catalog


def course(course_id: str = "CS 2110") -> PrereqRule:
    return PrereqRule(op="course", course=course_id)


@given(strategies.rules)
def test_rules_survive_json(rule):  # PBT-02
    assert PrereqRule.model_validate_json(rule.model_dump_json()) == rule


@given(strategies.prereq_records)
def test_records_survive_json(record):  # PBT-02
    assert PrereqRecord.model_validate_json(record.model_dump_json()) == record


@given(strategies.envelopes)
def test_envelopes_survive_json(envelope):  # PBT-02
    kind = DerivedRecordEnvelope[PrereqRecord]
    assert kind.model_validate_json(envelope.model_dump_json()) == envelope


@given(
    status=st.sampled_from(RecordStatus),
    rule=st.none() | strategies.rules,
    score=st.none() | strategies.scores,
    checks=st.lists(st.just("failed"), max_size=2),
)
def test_status_always_matches_the_evidence(status, rule, score, checks):  # PBT-03
    """BR-U0-03 to 05: whatever is passed in, a contradictory record cannot be created."""
    allowed = {
        RecordStatus.TRUSTED: rule is not None and score is not None and not checks,
        RecordStatus.UNCERTAIN: bool(checks),
        RecordStatus.NONE: rule is None and not checks,
        RecordStatus.MISSING: rule is None and not checks,
    }[status]
    fields = {"status": status, "rule": rule, "model_score": score, "failed_checks": checks}
    try:
        PrereqRecord(course_id="CS 4780", **fields)
    except ValidationError:
        assert not allowed
    else:
        assert allowed


@pytest.mark.parametrize(
    "fields",
    [
        {"op": "course"},
        {"op": "course", "course": "permission of instructor"},
        {"op": "course", "course": "CS 2110", "children": [course()]},
        {"op": "and", "children": [course()]},
        {"op": "or", "children": [course(), course("CS 2800")], "course": "CS 3110"},
        {"op": "not", "children": [course(), course("CS 2800")]},
    ],
)
def test_malformed_rules_are_rejected(fields):
    with pytest.raises(ValidationError):
        PrereqRule.model_validate(fields)


def test_rules_have_a_size_limit():
    rule = course()
    for _ in range(MAX_RULE_DEPTH - 1):
        rule = PrereqRule(op="and", children=[rule, course()])
    with pytest.raises(ValidationError, match="levels deep"):
        PrereqRule(op="and", children=[rule, course()])

    half = PrereqRule(op="or", children=[course()] * MAX_RULE_COURSES)
    with pytest.raises(ValidationError, match="at most 40 courses"):
        PrereqRule(op="and", children=[half, course()])


def test_a_rule_lists_its_courses():
    rule = catalog.all_prereqs()["CS 4780"].rule
    assert list(rule.courses()) == ["CS 2110", "MATH 1920"]


def test_the_fixture_covers_every_status():
    assert set(catalog.all_prereqs()) == set(catalog.all_courses())
    assert {r.status for r in catalog.all_prereqs().values()} == set(RecordStatus)


def test_an_unknown_course_is_missing_not_free_of_prerequisites():
    assert derived_repo.get_prereq("CS 9999").status is RecordStatus.MISSING
