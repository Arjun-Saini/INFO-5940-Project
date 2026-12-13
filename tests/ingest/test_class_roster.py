"""The Cornell adapter, against a trimmed real response with made-up instructors (US-17, MC-05)."""

from __future__ import annotations

import copy
import json
import re
from datetime import date, time
from pathlib import Path

import httpx
import pytest

from app.ingest.sources import class_roster
from app.ingest.sources.base import CatalogExport, SourceError
from app.ingest.sources.class_roster import ClassRosterSource

RESPONSE = json.loads((Path(__file__).parents[1] / "fixtures/roster/classes.json").read_text())


def classes(*numbers):
    found = {c["catalogNbr"]: c for c in copy.deepcopy(RESPONSE["data"]["classes"])}
    return [found[n] for n in numbers or found]


def fetch(items=None, answers=None, subjects=("CS",), waits=None):
    """`answers`: one per request, each an exception or a response."""
    answers = answers or [httpx.Response(200, json={"data": {"classes": items}})]
    requests = []

    def handle(request):
        requests.append(request)
        answer = answers[min(len(requests), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    sleep = (waits if waits is not None else []).append
    export = ClassRosterSource(httpx.MockTransport(handle), sleep).fetch("FA26", list(subjects))
    return export, requests


def one(item):
    return fetch([item])[0].courses[0]


def test_a_real_response():
    export, requests = fetch(classes())
    assert str(requests[0].url) == f"{class_roster.URL}?roster=FA26&subject=CS"
    by_id = {c.course_id: c for c in export.courses}
    assert list(by_id) == ["CS 1112", "CS 2850", "CS 3110"]
    assert [(s.course, s.reason) for s in export.skipped] == [("CS 5785", "no section in Ithaca")]
    assert by_id["CS 1112"].forbidden_overlaps == ["CS 1110"]  # DEC-35, without itself
    assert by_id["CS 1112"].prereq_text == "MATH 1110 or equivalent."
    assert by_id["CS 3110"].coreq_text == "or prerequisites: CS 2800."  # DEC-29


def test_instructors_are_never_kept():  # DEC-31
    sent = json.dumps(classes())
    assert "zz999" in sent and "Imaginary" in sent
    saved = fetch(classes())[0].model_dump_json()
    assert not re.search("zz999|Imaginary|instructor|netid", saved, re.IGNORECASE)


def test_meetings_in_several_date_ranges_are_merged():
    lecture = next(s for s in one(classes("2850")[0]).sections if s.component == "LEC")
    assert len(lecture.meetings) == 1
    assert lecture.meetings[0].days == ["Mon", "Wed", "Fri"]
    assert lecture.meetings[0].start == time(10, 10)
    assert (lecture.start_date, lecture.end_date) == (date(2026, 8, 24), date(2026, 12, 7))


def test_fields_the_source_leaves_out_are_missing():  # DEC-19
    item = classes("1112")[0]
    del item["catalogPrereq"], item["catalogCoreq"], item["catalogEnrollmentPriority"]
    course = one(item)
    assert course.prereq_text is None and course.coreq_text is None
    assert course.enrollment_note == ""
    item["catalogPrereq"] = " "
    assert one(item).prereq_text == ""


def test_sections_without_a_time_are_kept():
    item = classes("1112")[0]
    section = item["enrollGroups"][0]["classSections"][0]
    section["meetings"] = [
        {"pattern": "", "timeStart": "", "timeEnd": "", "startDt": "08/24/2026", "endDt": ""}
    ]
    assert one(item).sections[0].meetings == []


def test_a_group_split_across_campuses_is_dropped_whole():  # G1
    item = classes("1112")[0]
    second = copy.deepcopy(item["enrollGroups"][0])
    for s in second["classSections"]:
        s["section"] = "9" + s["section"][1:]
    second["classSections"][0]["location"] = "NYCTECH"
    item["enrollGroups"].insert(0, second)
    assert {s.enroll_group for s in one(item).sections} == {2}
    item["enrollGroups"] = [second]
    export, _ = fetch([item, *classes("2850")])
    assert [s.reason for s in export.skipped] == ["no section in Ithaca"]


def _unknown_day(item):
    item["enrollGroups"][0]["classSections"][0]["meetings"][0]["pattern"] = "MX"


def _half_a_time(item):
    item["enrollGroups"][0]["classSections"][0]["meetings"][0]["timeEnd"] = ""


def _bad_date(item):
    item["enrollGroups"][0]["classSections"][0]["meetings"][0]["startDt"] = "2026-08-24"


def _same_number(item):
    item["enrollGroups"][0]["classSections"] *= 2


def _long_title(item):
    item["titleLong"] = "SECRET" * 100


def _no_title(item):
    del item["titleLong"]


@pytest.mark.parametrize(
    "damage", [_unknown_day, _half_a_time, _bad_date, _same_number, _long_title, _no_title]
)
def test_an_invalid_course_is_skipped_whole(damage):  # MC-05
    bad, good = classes("1112")[0], []
    damage(bad)
    for n in range(12):
        item = classes("2850")[0]
        item["catalogNbr"] = str(2000 + n)
        good.append(item)
    export, _ = fetch([bad, *good])
    assert len(export.courses) == 12
    assert [s.reason.split(":")[0] for s in export.skipped] == ["invalid"]
    assert "SECRET" not in export.model_dump_json()


def test_many_invalid_courses_stop_the_run():
    bad = classes("1112")[0]
    _unknown_day(bad)
    with pytest.raises(SourceError, match="1 of 2 courses were invalid"):
        fetch([bad, *classes("2850")])


def test_a_course_listed_twice_is_not_loaded_twice():
    items = [classes("2850")[0] for _ in range(12)]
    for n, item in enumerate(items):
        item["catalogNbr"] = str(2000 + max(n, 1))
    export, _ = fetch(items)
    assert len(export.courses) == 11 and "listed twice" in export.skipped[0].reason


def test_temporary_failures_are_tried_again():
    waits = []
    good = httpx.Response(200, json={"data": {"classes": classes("2850")}})
    export, requests = fetch(
        answers=[httpx.ConnectTimeout("slow"), httpx.Response(503), good], waits=waits
    )
    assert len(export.courses) == 1 and len(requests) == 3 and waits == [1.0, 2.0]


@pytest.mark.parametrize(
    "answer, message, tries",
    [
        (httpx.Response(500), "did not answer after 3 tries", 3),
        (httpx.ConnectError("down"), "did not answer after 3 tries", 3),
        (httpx.Response(404), "status 404", 1),
        (httpx.Response(302, headers={"Location": "https://example.com"}), "status 302", 1),
        (httpx.Response(200, text="<html>"), "malformed", 1),
        (httpx.Response(200, json={"data": {}}), "malformed", 1),
        (httpx.Response(200, json={"data": {"classes": []}}), "no CS courses", 1),
    ],
)
def test_other_failures_stop(answer, message, tries):
    waits = []
    with pytest.raises(SourceError, match=message):
        fetch(answers=[answer], waits=waits)
    assert len(waits) == tries - 1


def test_a_huge_answer_is_refused(monkeypatch):
    monkeypatch.setattr(class_roster, "MAX_BYTES", 100)
    with pytest.raises(SourceError, match="too large"):
        fetch(classes())


def test_requests_are_spaced_out():
    waits = []
    answers = [
        httpx.Response(200, json={"data": {"classes": classes("2850")}}),
        httpx.Response(200, json={"data": {"classes": classes("1112")}}),
    ]
    export, _ = fetch(answers=answers, subjects=("CS", "MATH"), waits=waits)
    assert len(export.courses) == 2 and waits == [1.0]


def test_export_round_trip():  # PBT-02 covers the derived file, this one has real content
    export, _ = fetch(classes())
    assert CatalogExport.model_validate_json(export.model_dump_json()) == export
