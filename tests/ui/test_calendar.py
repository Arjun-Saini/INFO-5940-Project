"""What the weekly calendar draws."""

from __future__ import annotations

from app.ui.schedules import DARK, LIGHT, OTHER, week_blocks, week_chart
from tests.fakes.planning import canned


def test_one_block_for_each_meeting_day():
    schedule = canned()[0]
    blocks = week_blocks(schedule)
    assert len(blocks) == sum(len(m.days) for s in schedule.sections for m in s.meetings)
    early = [b for b in blocks if b["section"] == "CS 4780-001"]
    assert {b["day"] for b in early} == {"Tue", "Thu"}
    assert early[0]["start"] == 8 + 5 / 60 and early[0]["time"] == "8:05 AM to 9:20 AM"


def test_the_week_shows_monday_to_friday_and_weekends_only_if_used():
    schedule = canned()[0]
    blocks = week_blocks(schedule)
    bar = week_chart(schedule, blocks, dark=False)["layer"][0]["encoding"]
    assert bar["x"]["scale"]["domain"] == ["Mon", "Tue", "Wed", "Thu", "Fri"]
    blocks[0] = blocks[0] | {"day": "Sat"}
    bar = week_chart(schedule, blocks, dark=False)["layer"][0]["encoding"]
    assert bar["x"]["scale"]["domain"][-1] == "Sat"


def test_every_block_fits_in_the_hours_shown():
    schedule = canned()[0]
    late = [b | {"start": 19.5, "end": 21 + 25 / 60} for b in week_blocks(schedule)]
    last, first = week_chart(schedule, late, dark=False)["encoding"]["y"]["scale"]["domain"]
    assert (first, last) == (8, 22)


def test_colors_follow_the_course_order_and_are_not_reused():
    schedule, blocks = canned()[0], week_blocks(canned()[0])
    for dark, palette in ((False, LIGHT), (True, DARK)):
        scale = week_chart(schedule, blocks, dark=dark)["layer"][0]["encoding"]["color"]["scale"]
        assert scale == {"domain": schedule.course_ids, "range": palette[:3]}
    section = schedule.sections[0]
    many = schedule.model_copy(
        update={"sections": [section.model_copy(update={"course_id": f"CS {n}"}) for n in range(9)]}
    )
    colors = week_chart(many, blocks, dark=False)["layer"][0]["encoding"]["color"]["scale"]["range"]
    assert colors == [*LIGHT, OTHER]
