"""The chat page: sidebar, conversation, interpretation panel and schedules."""

from __future__ import annotations

import threading
from datetime import time
from time import sleep

import pytest

from app import service
from app.models.chat import ChatResponse
from app.models.events import IcsFile
from app.models.materials import Citation
from app.models.planning import EnrollmentNote, SolveResult, TopicCourse, TopicSet
from app.state import load_state, save_state
from app.ui import conversation
from app.ui.session import Store
from tests.fakes import catalog, session
from tests.fakes import materials as fake
from tests.fakes.llm import say
from tests.fakes.session import SESSION
from tests.ui.page import answer, chat, click, send, shown

INJECTED = "<b>hi</b> ![x](http://evil.example) [y](http://evil.example)"


@pytest.fixture
def replies(monkeypatch):
    """Scripted answers of handle_message. Returns what was sent."""
    sent, queue = [], []

    def reply(session_id, text):
        sent.append((session_id, text))
        return queue.pop(0)

    monkeypatch.setattr(service, "handle_message", reply)
    return sent, queue


# --- Conversation ------------------------------------------------------------------------------


def test_messages_are_sent_once_in_one_session_and_stay_on_the_page(replies):
    sent, queue = replies
    queue += [answer(INJECTED), answer("second")]
    page = send(send(chat(), "hello"), "again")
    assert sent == [(SESSION, "hello"), (SESSION, "again")]
    assert [m.name for m in page.chat_message] == ["user", "assistant"] * 2
    raw = page.chat_message[1].markdown[0].value
    assert "<b>" not in raw and "](" not in raw.replace("\\]\\(", "")
    assert INJECTED in shown(page)


def test_a_new_browser_session_starts_empty():
    from app.ui.session import Store

    assert Store().session_id != Store().session_id and not Store().history


def test_an_error_is_shown_and_the_page_keeps_working(replies):
    _, queue = replies
    queue += [ChatResponse(trace_id="", intent="out_of_scope", reply="No model.", error=True)]
    page = send(chat(), "hello")
    assert page.error[0].value.replace("\\", "") == "No model."


def test_the_database_being_down_is_explained(monkeypatch):
    def down(_):
        raise service.UserFacingError("Can't reach the database.")

    monkeypatch.setattr(service, "list_courses", down)
    assert "Can't reach the database." in shown(chat())


def test_citations_open_to_document_section_page_and_text(replies):
    _, queue = replies
    cited = Citation(
        label="C1", chunk_id="x", document="cs3780-syllabus.pdf", section="Late Policy", pages="3",
        text="Up to 48 hours late.\n" + INJECTED,
    )  # fmt: skip
    queue += [answer("48 hours [C1].", citations=[cited], verified=True)]
    page = send(chat(), "late policy?")
    text = shown(page)
    assert "**cs3780-syllabus.pdf**, Late Policy, p. 3" in text
    assert "Up to 48 hours late." in text and INJECTED in text
    assert "Could not verify" not in text


@pytest.mark.parametrize("verified, labeled", [(False, True), (True, False), (None, False)])
def test_only_unverified_answers_are_labeled(replies, verified, labeled):
    replies[1].append(answer(verified=verified))
    assert ("Could not verify from your materials" in shown(send(chat(), "x"))) is labeled


def test_a_calendar_file_in_a_reply_can_be_downloaded(replies):
    file = IcsFile(filename="deadlines.ics", content=b"BEGIN", event_count=1)
    replies[1].append(answer(calendar_file=file))
    page = send(chat(), "export")
    assert page.get("download_button")[0].label == "Download 1 confirmed deadline (.ics)"


# --- Sidebar -----------------------------------------------------------------------------------


def test_completed_courses_are_searchable_by_code_and_title_and_saved():
    page = chat()
    box = page.multiselect(key="completed-courses")
    assert f"CS 4780 {catalog.all_courses()['CS 4780'].title}" in box.options
    assert "MATH 1920" in box.options
    box.set_value(["CS 2110", "MATH 1920"]).run()
    assert load_state(SESSION).completed_courses == ["CS 2110", "MATH 1920"]


def test_equivalents_are_labeled_unverified_and_can_be_removed():
    page = chat()
    page.text_input(key="equivalent-text").set_value("Java OOP, equivalent to CS 2110")
    click(page, "equivalent-add")
    assert load_state(SESSION).reported_equivalents == ["Java OOP, equivalent to CS 2110"]
    assert load_state(SESSION).completed_courses == []
    assert "Unverified" in shown(page) and "Java OOP, equivalent to CS 2110" in shown(page)
    assert page.text_input(key="equivalent-text").value == ""
    click(page, "equivalent-remove-0")
    assert load_state(SESSION).reported_equivalents == []


def test_an_entry_that_is_too_long_is_refused_and_kept_for_editing():
    page = chat()
    page.text_input(key="equivalent-text").set_value("x" * 201)
    click(page, "equivalent-add")
    assert "Keep each entry under 200 characters." in shown(page)
    assert load_state(SESSION).reported_equivalents == []
    assert page.text_input(key="equivalent-text").value == "x" * 201


def test_changing_completed_courses_marks_the_schedules_as_outdated():
    page = chat(session.planned())
    assert "changed after these schedules" not in shown(page)
    page.multiselect(key="completed-courses").set_value(["CS 2110"]).run()
    assert "Your completed courses changed after these schedules were made." in shown(page)


def test_my_courses_and_upload_need_a_kept_schedule():
    page = chat(session.planned())
    assert "Keep a schedule first" in shown(page) and not page.get("file_uploader")
    click(page, "schedule-A-keep")
    assert "Keep a schedule first" not in shown(page) and page.get("file_uploader")


# --- Upload ------------------------------------------------------------------------------------


def upload(page, name, data):
    page.get("file_uploader")[0].set_value((name, data, "application/pdf")).run()
    return click(page, "upload-submit")


def test_upload_then_the_same_file_again(store):
    page = chat(session.kept())
    page.selectbox(key="upload-course").set_value(fake.COURSE).run()
    upload(page, "syllabus.pdf", fake.syllabus())
    assert f"Added syllabus.pdf for {fake.COURSE}." in shown(page)
    assert f"{fake.COURSE}: syllabus.pdf, 6 pages" in shown(page)
    click(page, "upload-submit")
    assert f"You already uploaded this file for {fake.COURSE}." in shown(page)


def test_a_file_that_is_not_a_pdf_is_refused_without_details(store):  # MS-03
    page = chat(session.kept())
    upload(page, "notes.pdf", b"PK\x03\x04 not a pdf")
    assert len(page.error) == 1 and "Traceback" not in shown(page)
    assert service.list_documents(SESSION) == []


# --- Interpretation panel ----------------------------------------------------------------------


def ml(count=2):
    def course(course_id, confidence, uncertain=False):
        return TopicCourse(
            course_id=course_id, title=f"Title of {course_id}", confidence=confidence,
            justification=f"Why {course_id}", uncertain=uncertain, selected=not uncertain,
        )  # fmt: skip

    courses = [course("CS 4780", 0.97), course("CS 4740", 0.9), course("CS 4786", 0.62, True)]
    return TopicSet(tag="ml", count=count, courses=courses)


def test_the_demo_message_fills_the_panel(model):
    model.route("plan_schedule")
    model.replies = [say("ok")]
    model.draft(
        no_class_days=["Fri"],
        topics=[{"phrase": "ML electives", "tag": "ml", "count": 2}],
        include_courses=["CS 4820"],
    )
    page = send(chat(), "I need 2 ML electives and no Friday classes, and also CS 4820.")
    assert page.multiselect(key="panel-no-days").value == ["Fri"]
    assert page.multiselect(key="panel-include").value == ["CS 4820"]
    assert page.number_input(key="panel-credits-min").value == 12
    assert page.number_input(key="panel-credits-max").value == 18
    assert page.number_input(key="panel-topic-0-count").value == 2
    assert page.checkbox(key="panel-topic-0-CS 4780").value is True
    text = shown(page)
    assert "Default range" in text and "hard limits" in text and "preferences" in text


def test_topic_courses_show_confidence_reason_and_uncertainty():
    page = chat(session.planned(topic_sets=[ml()]))
    sure, unsure = (page.checkbox(key=f"panel-topic-0-{c}") for c in ("CS 4780", "CS 4786"))
    assert "97% match" in sure.label and "uncertain" not in sure.label
    assert "**uncertain**, 62% match" in unsure.label and unsure.value is False
    assert "Why CS 4780" in sure.help
    # Long titles are cut off on screen, so the label must come before them.
    assert unsure.label.index("uncertain") < unsure.label.index("Title of")


def test_every_edit_reaches_the_solver(solver):
    page = chat(session.planned(topic_sets=[ml()], inclusions=["CS 4820"]))
    page.multiselect(key="panel-no-days").set_value(["Fri"])
    page.selectbox(key="panel-earliest").set_value(time(9, 30))
    page.number_input(key="panel-credits-max").set_value(16.0)
    page.number_input(key="panel-target").set_value(14.0)
    page.multiselect(key="panel-include").set_value([])
    page.multiselect(key="panel-exclude").set_value(["CS 4320"])
    page.multiselect(key="panel-free-days").set_value(["Mon"])
    page.checkbox(key="panel-topic-0-CS 4740").set_value(False)
    page.checkbox(key="panel-topic-0-CS 4786").set_value(True)
    click(page, "panel-find")

    sent = solver.calls[0][0]
    assert sent.hard.no_days == ["Fri"] and sent.hard.earliest_start == time(9, 30)
    assert (sent.credit_range.min, sent.credit_range.max) == (12, 16)
    assert not sent.credit_range.is_default
    assert sent.soft.credit_target == 14 and sent.soft.free_days == ["Mon"]
    assert sent.inclusions == [] and sent.exclusions == ["CS 4320"]
    assert [c.course_id for c in sent.topic_sets[0].courses if c.selected] == ["CS 4780", "CS 4786"]
    assert load_state(SESSION).interpretation == sent


def test_an_unedited_panel_sends_the_same_request(solver):
    state = session.planned(topic_sets=[ml()], inclusions=["CS 4820"])
    click(chat(state), "panel-find")
    assert solver.calls[0][0] == state.interpretation


def test_a_topic_limit_can_be_removed(solver):
    page = chat(session.planned(topic_sets=[ml()]))
    page.number_input(key="panel-topic-0-count").set_value(0)
    click(page, "panel-find")
    assert solver.calls[0][0].topic_sets == []


def test_contradicting_credits_are_explained_and_the_edits_stay(solver):
    page = chat(session.planned())
    page.number_input(key="panel-credits-min").set_value(20.0)
    click(page, "panel-find")
    assert "minimum credits must not exceed the maximum" in shown(page)
    assert not solver.calls and page.number_input(key="panel-credits-min").value == 20


def test_an_unknown_topic_is_explained():
    page = chat(session.planned(unmatched_topics=["quantum"]))
    assert "No topic matches quantum." in shown(page)


# --- Schedules ---------------------------------------------------------------------------------


def test_three_cards_side_by_side_with_prerequisites_for_every_course():
    state = session.planned()
    state.completed_courses = ["CS 2110", "MATH 1920", "CS 2800"]
    state.candidates[0].preferences_met = ["No class on Fri"]
    state.candidates[0].enrollment_notes = [
        EnrollmentNote(course_id="CS 4740", text="Limited to: <i>majors</i>.")
    ]
    page = chat(state)
    text = shown(page)
    assert [f"Schedule {x}" in text for x in "ABC"] == [True] * 3
    assert "**12 credits**" in text and "Preferences met: No class on Fri" in text
    assert "Limited to: <i>majors</i>." in text
    assert "To confirm before you enroll: CS 4782" in text
    labels = [e.label for e in page.expander]
    assert labels.count("Prerequisites met") == 7 and labels.count("Prerequisites to confirm") == 2
    assert "**Rule:** (CS 2110 or equivalent) and MATH 1920" in text
    assert "**Catalog text:** CS 2110 or equivalent, and MATH 1920" in text
    assert "Why: CS 2110 completed; MATH 1920 completed" in text
    assert text.count("Derived automatically, not verified") == 2  # CS 4782, in B and C


def test_keeping_marks_the_schedule_and_lists_its_courses():
    page = click(chat(session.planned()), "schedule-B-keep")
    assert load_state(SESSION).active_schedule.label == "B"
    assert page.button(key="schedule-B-keep").disabled
    assert not page.button(key="schedule-A-keep").disabled
    assert shown(page).count("Active") == 1
    assert any("**CS 4782**" in m.value for m in page.sidebar.markdown)


def test_a_new_schedule_a_is_not_marked_as_the_kept_one():  # D4
    state = session.kept()
    state.candidates = [state.candidates[1].model_copy(update={"label": "A"})]
    page = chat(state)
    assert not page.button(key="schedule-A-keep").disabled and "Active" not in shown(page)


@pytest.mark.parametrize("button, field", [("pin", "pin"), ("exclude", "exclude")])
def test_pin_and_exclude_a_solver_chosen_course(solver, button, field):
    state = session.planned()
    state.candidates[0].solver_chosen = ["CS 4740"]
    page = chat(state)
    assert "Solver-chosen" in shown(page)
    assert [b.key for b in page.button if "-pin" in b.key] == ["schedule-A-CS 4740-pin"]
    click(page, f"schedule-A-CS 4740-{button}")
    assert getattr(solver.calls[0][1], field) == ["CS 4740"]
    plan = load_state(SESSION).interpretation
    assert (plan.inclusions if field == "pin" else plan.exclusions) == ["CS 4740"]


def test_an_impossible_request_keeps_the_old_schedules_and_says_so(solver):
    solver.result = SolveResult(kind="infeasible", conflicts=["CS 4820 meets on Friday"])
    page = click(chat(session.planned()), "panel-find")
    text = shown(page)
    assert "CS 4820 meets on Friday" in text and "Nothing fits your new limits." in text


def test_a_solver_failure_is_shown(monkeypatch):
    from app.tools import planning
    from tests.fakes.planning import unavailable

    monkeypatch.setattr(planning, "solve_with_checks", unavailable)
    page = click(chat(session.planned()), "panel-find")
    assert "Building schedules isn't available yet." in shown(page)


def test_a_new_plan_marks_the_old_schedules(replies):
    state = session.planned()
    replies[1].append(answer(interpretation=state.interpretation))
    page = send(chat(state), "actually, no Mondays")
    assert "These schedules are from before your last change." in shown(page)


def folded(page):
    return {e.label: not e.proto.expanded for e in page.main.expander if e.label.startswith("**")}


PANEL = "**How I read your request**"


def test_the_panel_opens_for_planning_and_folds_once_schedules_are_found(replies, solver):  # G5
    """The schedules stay in view beside the conversation, so only the panel folds."""
    state = session.planned()
    page = chat(state)
    assert folded(page) == {PANEL: True}
    replies[1].append(answer("48 hours"))
    assert folded(send(page, "late policy?")) == {PANEL: True}
    replies[1].append(answer(interpretation=state.interpretation))
    assert folded(send(page, "no Mondays")) == {PANEL: False}
    assert folded(click(page, "panel-find")) == {PANEL: True}


def test_a_time_limit_can_be_cleared(solver):
    state = session.planned()
    state.interpretation.hard.latest_end = time(17, 20)  # not one of the half-hour choices
    page = chat(state)
    assert page.selectbox(key="panel-latest").value == time(17, 20)
    page.selectbox(key="panel-latest").set_value(None)
    click(page, "panel-find")
    assert solver.calls[0][0].hard.latest_end is None


def test_a_question_left_unfinished_stays_on_the_page(replies):  # G8
    page = chat()
    page.session_state["store"].waiting.append("late policy?")
    page.run()
    assert "late policy?" in shown(page) and "Still working on this" in shown(page)
    page.session_state["store"].waiting.clear()
    assert "Still working on this" not in shown(page.run())


def test_a_change_waits_for_the_answer_so_neither_is_lost(monkeypatch):  # G9
    """The service saves the whole session when an action ends."""
    save_state(session.planned())
    store, started = Store(session_id=SESSION), threading.Event()

    def slow(session_id, text):
        with service._request("handle_message", session_id) as (_, state):
            started.set()
            sleep(0.3)
            state.current_course = "CS 4780"
        return answer()

    monkeypatch.setattr(service, "handle_message", slow)
    answering = threading.Thread(target=conversation._send, args=(store, "late policy?"))
    answering.start()
    assert started.wait(5)
    store.attempt("plan", lambda: service.keep_schedule(SESSION, "A"))
    answering.join()
    state = load_state(SESSION)
    assert state.current_course == "CS 4780" and state.active_schedule.label == "A"
    assert store.waiting == [] and len(store.history) == 2


def test_an_answer_makes_the_deadline_page_read_again(replies):
    """A question about a due date can find a document's deadlines for the first time."""
    replies[1].append(answer("Friday"))
    page = chat()
    store = page.session_state["store"]
    store.reviews["doc"], store.export = [], "old"
    send(page, "when is HW3 due?")
    assert store.reviews == {} and store.export is None


def test_new_schedules_read_their_course_details_again(solver):
    page = chat(session.planned())
    store = page.session_state["store"]
    old = store.details["CS 4740"]
    click(page, "panel-find")
    assert store.details["CS 4740"] is not old


def test_an_unexpected_error_is_logged_without_its_message(monkeypatch, caplog):  # NFR-SEC-15
    def fail(session_id, text):
        raise RuntimeError(text)

    monkeypatch.setattr(service, "handle_message", fail)
    page = send(chat(), "private words")
    assert "Something went wrong" in page.error[0].value
    assert "private words" not in page.error[0].value
    assert "RuntimeError" in caplog.text and "private words" not in caplog.text
    assert page.session_state["store"].waiting == []


# --- The week ahead ----------------------------------------------------------------------------


def test_a_heavy_week_is_flagged_with_an_order_to_work_in(events):
    from datetime import timedelta

    from app.models.events import CandidateEvent, EventStatus
    from app.tools.workload import today

    def due(name, days, n):
        return CandidateEvent(
            event_id=f"doc-e{n}", document_id="doc", course_id="CS 4780", assignment=name,
            original_wording=name, interpreted=today() + timedelta(days=days),
            source_chunk_id="c", status=EventStatus.CONFIRMED,
        )  # fmt: skip

    events.add(due("HW3", 1, 1), due("Prelim 1", 3, 2), due("Final project", 5, 3))
    page = chat(session.kept())
    text = shown(page)
    assert "Heavy week ahead" in text and "3 deadlines" in text and "Suggested order" in text
    assert text.index("Prelim 1") < text.index("HW3")  # the exam needs starting first
    assert page.toast and "Heavy week ahead" in page.toast[0].value


def test_no_week_card_before_a_schedule_is_kept():
    assert "next 7 days" not in shown(chat(session.planned()))


# --- Trace viewer ------------------------------------------------------------------------------


def _developer_mode(monkeypatch, on: bool) -> None:
    from app.config import get_settings

    monkeypatch.setenv("DEVELOPER_MODE", str(on).lower())
    get_settings.cache_clear()


def test_students_get_no_trace_viewer(monkeypatch):  # DEC-46
    from app.ui import sidebar

    _developer_mode(monkeypatch, False)
    page = chat(session.kept())
    assert "traces" not in sidebar.PAGES
    assert "Traces" not in [link.proto.label for link in page.get("page_link")]
    assert "Plan" in [link.proto.label for link in page.get("page_link")]


def test_developers_get_the_trace_viewer_in_the_sidebar(monkeypatch):  # DEC-46
    from app.ui import sidebar

    _developer_mode(monkeypatch, True)
    page = chat(session.kept())
    assert "traces" in sidebar.PAGES
    assert "Traces" in [link.proto.label for link in page.get("page_link")]


def test_without_developer_mode_the_viewer_shows_nothing_even_if_reached(monkeypatch):
    from streamlit.testing.v1 import AppTest

    from app.ui.session import Store

    _developer_mode(monkeypatch, False)

    def traces_only():
        from app.ui import traces
        from app.ui.session import guarded, store

        guarded(lambda: traces.show(store()))

    page = AppTest.from_function(traces_only, default_timeout=30)
    page.session_state["store"] = Store(session_id=SESSION)
    page.run()
    assert "available" in page.error[0].value
    assert not page.metric and not page.dataframe


def test_the_trace_viewer_lists_requests_and_shows_their_steps(replies, monkeypatch):
    from streamlit.testing.v1 import AppTest

    _developer_mode(monkeypatch, True)

    from app.tracing import Trace, record_trace
    from app.ui.session import Store

    trace = Trace(session_id=SESSION, action="handle_message", intent="ask_deadline")
    with trace.span("route_message") as span:
        span.set(intent="ask_deadline", confidence=0.9)
    record_trace(trace)

    def traces_only():
        from app.ui import traces
        from app.ui.session import guarded, store

        guarded(lambda: traces.show(store()))

    page = AppTest.from_function(traces_only, default_timeout=30)
    page.session_state["store"] = Store(session_id=SESSION)
    page.run()
    assert not page.exception
    assert [m.label for m in page.metric][:3] == ["Requests", "Median latency", "95th percentile"]
    assert page.metric[0].value == "1"
    assert page.dataframe[0].value["Action"].tolist() == ["handle_message"]
