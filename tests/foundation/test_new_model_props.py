"""Properties of the models and rules added by the direct edits (code plan step 6).

PBT-02 round-trips for every new model, and PBT-03 invariants for the week ahead (BR-54 to
BR-57) and the trace percentiles."""

from __future__ import annotations

import zlib
from datetime import date, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.tools import workload
from app.tools.traces import percentile
from tests import strategies as own

LEVELS = ["none", "light", "normal", "heavy"]
TODAY = date(2026, 12, 14)


@given(
    st.one_of(
        own.accounts, own.week_items, own.week_loads, own.trace_spans, own.trace_summaries,
        own.trace_details, own.trace_stats, own.student_events(),
    )
)  # fmt: skip
def test_every_new_model_survives_json(value):  # PBT-02
    assert type(value).model_validate_json(value.model_dump_json()) == value


def _near(event):
    """The event moved to within two weeks of TODAY, so the week ahead has something to count."""
    offset = timedelta(days=zlib.crc32(event.event_id.encode()) % 15 - 2)
    value = event.interpreted
    if value is None:
        return event
    if hasattr(value, "date"):
        moved = value.replace(year=TODAY.year, month=TODAY.month, day=TODAY.day) + offset
    else:
        moved = TODAY + offset
    return event.model_copy(update={"interpreted": moved})


week_events = st.lists(
    st.one_of(own.events(), own.student_events()).map(_near), max_size=8,
    unique_by=lambda e: e.event_id,
)  # fmt: skip


@given(week_events)
def test_the_week_ahead_keeps_its_rules(events):  # PBT-03, BR-54 to BR-57
    week = workload.assess(events, TODAY)
    end = TODAY + timedelta(days=6)
    assert week.start == TODAY and week.end == end
    for item in week.items:
        assert TODAY <= item.due <= end
        assert TODAY <= item.start_by <= item.due
        lead = timedelta(days=workload.LEAD_DAYS[item.kind])
        assert item.start_by == max(TODAY, item.due - lead)
    keys = [
        (i.start_by, -workload.WEIGHT[i.kind], i.due, i.course_id, i.assignment) for i in week.items
    ]
    assert keys == sorted(keys)
    assert week.weight == sum(workload.WEIGHT[i.kind] for i in week.items)
    assert [i for i in week.items if i.kind == "exam"] == week.exams


@given(week_events, own.events())
def test_one_more_deadline_never_makes_the_week_lighter(events, extra):  # PBT-03
    extra = _near(extra)
    if any(e.event_id == extra.event_id for e in events):
        return
    before = workload.assess(events, TODAY)
    after = workload.assess([*events, extra], TODAY)
    assert after.weight >= before.weight
    assert LEVELS.index(after.level) >= LEVELS.index(before.level)


PROJECT_WORDS = ["project", "milestone", "proposal", "report", "paper", "essay", "presentation"]


@given(st.sampled_from(PROJECT_WORDS), own.words, own.words)
def test_a_name_with_a_project_word_is_a_project(word, before, after):  # PBT-03, BR-55
    assert workload.kind_of(f"{before} {word} {after}") == "project"


@given(st.lists(st.integers(0, 10**6), min_size=1, max_size=50), st.integers(1, 99))
def test_a_percentile_is_a_measured_value_and_rises_with_the_percentile(values, p):  # PBT-03
    assert percentile(values, p) in values
    assert percentile(values, p) <= percentile(values, min(p + 1, 100))
