"""The two actions U5 adds to the service: list_courses (US-01) and course_details (US-04)."""

from __future__ import annotations

import pytest

from app import service
from app.db import courses_repo, derived_repo
from app.models.courses import Course
from app.models.derived import PrereqRecord, PrereqRule
from app.models.planning import PrereqStatus
from tests.fakes import catalog
from tests.fakes.session import SESSION

DEMO_COMPLETED = [
    "CS 1110", "CS 2110", "CS 2800", "CS 3110", "CS 3410", "MATH 1910", "MATH 1920", "MATH 2940",
]  # fmt: skip
MET, UNMET, CONFIRM = PrereqStatus.MET, PrereqStatus.UNMET, PrereqStatus.NEEDS_CONFIRMATION


def details(course_id):
    (found,) = service.course_details(SESSION, [course_id])
    return found


def test_the_list_has_ingested_courses_and_those_only_rules_mention():
    listed = service.list_courses(SESSION)
    titles = {c.course_id: c.title for c in listed.courses}
    assert listed.term == "FA26"
    assert titles["CS 4780"] == catalog.all_courses()["CS 4780"].title
    assert titles["MATH 1920"] is None  # only in CS 4780's rule
    assert list(titles) == sorted(titles)


def test_every_demo_course_is_in_the_real_list(monkeypatch):
    catalog.install(monkeypatch, real=True)
    listed = {c.course_id for c in service.list_courses(SESSION).courses}
    assert set(DEMO_COMPLETED) <= listed


def test_met_and_unmet_show_the_rule_source_and_reason():
    service.set_completed_courses(SESSION, ["CS 2110", "MATH 1920"], [])
    found = details("CS 4780")
    assert found.title == catalog.all_courses()["CS 4780"].title
    assert found.prereqs.status is MET and not found.rule_uncertain
    assert found.prereqs.rule_text == "(CS 2110 or equivalent) and MATH 1920"
    assert found.prereqs.source_text == "CS 2110 or equivalent, and MATH 1920"
    assert found.prereqs.reason == "CS 2110 completed; MATH 1920 completed"

    service.set_completed_courses(SESSION, ["MATH 1920"], [])
    assert details("CS 4780").prereqs.status is UNMET


def test_an_unverified_equivalent_needs_confirmation_though_the_rule_is_trusted():
    service.set_completed_courses(SESSION, ["MATH 1920"], ["Java OOP, equivalent to CS 2110"])
    found = details("CS 4780")
    assert found.prereqs.status is CONFIRM and not found.rule_uncertain


def test_uncertain_and_missing_rules():
    uncertain, missing = service.course_details(SESSION, ["CS 4410", "CS 4999"])
    assert uncertain.rule_uncertain and uncertain.prereqs.status is CONFIRM
    assert "permission of instructor" in uncertain.prereqs.reason
    assert not missing.rule_uncertain and missing.prereqs.status is CONFIRM  # nothing was derived


@pytest.mark.parametrize("status, uncertain", [("trusted", False), ("uncertain", True)])
def test_a_cross_listed_rule_is_labeled_by_its_own_record(monkeypatch, status, uncertain):
    """DEC-37: CS 5820 lists nothing, so CS 4820's text and its label are shown."""
    rule = PrereqRule(op="course", course="CS 2800")
    records = {
        "CS 5820": PrereqRecord(course_id="CS 5820", status="none"),
        "CS 4820": PrereqRecord(
            course_id="CS 4820", status=status, rule=rule, source_text="CS 2800", model_score=0.9,
            failed_checks=["wording"] if uncertain else [],
        ),
    }  # fmt: skip
    twins = [
        Course(course_id=a, title=a, cross_listings=[b], credits_min=4, credits_max=4)
        for a, b in (("CS 4820", "CS 5820"), ("CS 5820", "CS 4820"))
    ]
    monkeypatch.setattr(courses_repo, "all_courses", lambda: twins)
    monkeypatch.setattr(derived_repo, "get_prereqs", lambda ids: {c: records[c] for c in ids})
    found = details("CS 5820")
    assert found.prereqs.status is CONFIRM and found.prereqs.source_text == "CS 2800"
    assert found.rule_uncertain is uncertain


@pytest.mark.parametrize("bad", ["CS 9999", "not a course", "<b>"])
def test_an_unknown_course_is_refused(bad):
    with pytest.raises(service.UserFacingError, match="not in this term's catalog"):
        service.course_details(SESSION, ["CS 4780", bad])
