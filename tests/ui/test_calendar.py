"""What the weekly calendar draws."""

from __future__ import annotations

import re

from app.ui.schedules import DARK, LIGHT, OTHER, colors, hours, week_blocks, week_html
from tests.fakes.planning import canned


def days(page: str) -> list[str]:
    return re.findall(r'class="cp-week-day">(\w+)<', page)


def test_one_block_for_each_meeting_day():
    schedule = canned()[0]
    blocks = week_blocks(schedule)
    assert len(blocks) == sum(len(m.days) for s in schedule.sections for m in s.meetings)
    early = [b for b in blocks if b["section"] == "CS 4780-001"]
    assert {b["day"] for b in early} == {"Tue", "Thu"}
    assert early[0]["start"] == 8 + 5 / 60 and early[0]["time"] == "8:05 AM to 9:20 AM"


def test_the_week_shows_monday_to_friday_and_weekends_only_if_used():
    schedule = canned()[0]
    palette = colors(schedule, dark=False)
    assert days(week_html(schedule, palette, [])) == ["Mon", "Tue", "Wed", "Thu", "Fri"]
    section = schedule.sections[0]
    meeting = section.meetings[0].model_copy(update={"days": ["Sat"]})
    weekend = schedule.model_copy(
        update={"sections": [section.model_copy(update={"meetings": [meeting]})]}
    )
    assert days(week_html(weekend, palette, []))[-1] == "Sat"


def test_a_day_kept_free_is_marked_and_every_block_is_drawn():
    schedule = canned()[0]
    page = week_html(schedule, colors(schedule, dark=False), ["Fri"])
    assert page.count("Kept free") == 1
    assert page.count('class="cp-block"') == len(week_blocks(schedule))


def test_every_block_fits_in_the_hours_shown():
    late = [b | {"start": 19.5, "end": 21 + 25 / 60} for b in week_blocks(canned()[0])]
    assert hours(late) == (8, 22)
    assert hours(week_blocks(canned()[0])) == (8, 18)


def test_colors_follow_the_course_order_and_are_not_reused():
    schedule = canned()[0]
    for dark, palette in ((False, LIGHT), (True, DARK)):
        assert list(colors(schedule, dark=dark).values()) == palette[:3]
    section = schedule.sections[0]
    many = schedule.model_copy(
        update={"sections": [section.model_copy(update={"course_id": f"CS {n}"}) for n in range(9)]}
    )
    assert list(colors(many, dark=False).values()) == [*LIGHT, OTHER]


def test_course_text_is_escaped():
    schedule = canned()[0]
    section = schedule.sections[0].model_copy(update={"course_id": "<b>CS</b>"})
    bad = schedule.model_copy(update={"sections": [section]})
    page = week_html(bad, colors(bad, dark=False), [])
    assert "<b>CS</b>" not in page and "&lt;b&gt;CS&lt;/b&gt;" in page
