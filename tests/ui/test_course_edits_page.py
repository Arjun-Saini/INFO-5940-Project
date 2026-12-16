"""Adding and removing courses on the Plan page (US-26, BR-34)."""

from __future__ import annotations

from app.state import load_state
from app.ui.schedules import EDITED_TAB, LOSE_EDITS
from tests.fakes import session
from tests.fakes.session import SESSION
from tests.ui.page import chat, click, shown

PASSED = ["CS 1110", "CS 2110", "CS 2800", "MATH 1920"]


def kept_page():
    state = session.kept()
    state.completed_courses = list(PASSED)
    return chat(state)


def add(page, course_id, key="schedule-A"):
    page.selectbox(key=f"{key}-add-course").set_value(course_id).run()
    return click(page, f"{key}-add-submit")


def test_only_the_kept_schedule_can_be_edited():
    page = kept_page()
    assert page.selectbox(key="schedule-A-add-course")
    assert page.button(key="schedule-A-CS 4740-remove")
    assert not [b for b in page.button if b.key == "schedule-B-CS 4782-remove"]
    assert "Type a code or title" in page.selectbox(key="schedule-A-add-course").placeholder


def test_adding_a_course_gives_the_edited_schedule_its_own_tab():
    page = add(kept_page(), "CS 4300")
    assert not page.error
    assert load_state(SESSION).active_schedule.added == ["CS 4300"]
    assert page.tabs[0].label.startswith(EDITED_TAB)
    assert "Your schedule" in shown(page)
    assert page.button(key="schedule-yours-CS 4300-remove")


def test_a_warning_is_shown_and_the_schedule_is_not_called_checked():
    page = add(kept_page(), "CS 4786")  # needs MATH 2940
    assert "The prerequisites of CS 4786 are not met" in shown(page)
    assert "Checked" not in [b.proto.label for b in page.get("badge")]


def test_a_clash_is_explained_and_nothing_changes():
    page = add(kept_page(), "CS 4110")
    assert "same time" in shown(page)
    assert not load_state(SESSION).active_schedule.edited


def test_removing_a_course():
    page = click(kept_page(), "schedule-A-CS 4740-remove")
    assert load_state(SESSION).active_schedule.course_ids == ["CS 4780", "CS 4820"]
    assert page.tabs[0].label.startswith(EDITED_TAB)


def test_keeping_another_schedule_after_an_edit_asks_first():  # BR-34
    page = add(kept_page(), "CS 4300")
    click(page, "schedule-B-keep")
    assert not page.error and LOSE_EDITS in shown(page)
    assert load_state(SESSION).active_schedule.edited
    click(page, "schedule-B-keep")
    assert not load_state(SESSION).active_schedule.edited
    assert load_state(SESSION).active_schedule.label == "B"
