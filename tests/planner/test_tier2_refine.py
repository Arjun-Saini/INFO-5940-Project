"""US-07's last criterion (BR-28) and U3's part of "nothing too heavy" (BR-29)."""

from __future__ import annotations

import pytest

from app import service
from app.agents import planner
from app.config import get_settings
from app.models.planning import CreditRange, Interpretation, SoftPreferences, SolveResult
from app.router import resolve_pending
from app.state import load_state, save_state
from app.tools import planning
from tests.fakes import catalog, session
from tests.fakes.llm import call, say
from tests.fakes.session import SESSION

JORDAN = ["CS 1110", "CS 2110", "CS 2800", "CS 3110", "CS 3410",
          "MATH 1910", "MATH 1920", "MATH 2940"]  # fmt: skip
DEMO = "I need 2 ML electives and no Friday classes, and I also want to take CS 3700."


@pytest.fixture
def demo(model, monkeypatch):
    """The demo on the real FA26 data: planned and solved, nothing kept."""
    catalog.install(monkeypatch, real=True)
    service.set_completed_courses(SESSION, JORDAN, [])
    model.route("plan_schedule")
    model.replies = [say("ok")]
    model.draft(
        no_class_days=["Fri"],
        topics=[{"phrase": "ML electives", "tag": "ml", "count": 2}],
        include_courses=["CS 3700"],
    )
    interpretation = service.handle_message(SESSION, DEMO).interpretation
    model.replies = [say("ok")]
    result = service.solve_confirmed(SESSION, interpretation).result
    assert "CS 3780-001" in {s.section_id for s in result.schedules[0].sections}
    return result


def swap_3780(model):
    model.route("refine_schedule", courses=["CS 3780"])
    model.replies = [call("solve_schedule", replace_sections=["CS 3780-001"]), say("Sorry.")]
    return service.handle_message(SESSION, "swap out the CS 3780 lecture")


def test_when_no_other_section_fits_it_offers_to_replace_the_course(model, demo):  # US-07
    response = swap_3780(model)
    assert response.reply.startswith("No other section of CS 3780 fits")
    assert response.reply.endswith("Should I replace CS 3780 with a different course instead?")
    pending = load_state(SESSION).pending
    assert pending.yes_no and pending.options[0].request == (
        "replace CS 3780 with a different course"
    )
    assert load_state(SESSION).candidates == demo.schedules  # nothing changed yet


def test_yes_runs_the_replacement_without_asking_the_router(model, demo):  # BR-28
    swap_3780(model)
    routed = len([s for s in model.seen if s.get("schema") == "RouterOutput"])
    model.replies = [call("solve_schedule", drop_courses=["CS 3780"]), say("Done.")]
    response = service.handle_message(SESSION, "yes please")
    assert len([s for s in model.seen if s.get("schema") == "RouterOutput"]) == routed
    assert "Request: replace CS 3780 with a different course" in str(model.seen[-2]["messages"])
    assert response.schedules
    for schedule in response.schedules:
        assert "CS 3780" not in schedule.course_ids and "CS 3700" in schedule.course_ids
    assert load_state(SESSION).pending is None


def test_anything_else_is_routed_as_usual(model, demo):
    swap_3780(model)
    model.route("out_of_scope")
    response = service.handle_message(SESSION, "no, leave it")
    assert response.intent == "out_of_scope"  # the router decided, as for any message
    assert load_state(SESSION).pending is None


@pytest.mark.parametrize(
    "text, resumes",
    [
        ("yes", True),
        ("yes please", True),
        ("sure", True),
        ("ok replace it", True),
        ("no", False),
        ("yes but keep it", False),  # a "no" word wins
        ("don't", False),
        ("2", False),  # a yes-or-no question has no numbered options
        ("the second one", False),
        ("what else is there?", False),  # a question is a new request
        ("yes, and also add CS 4820 and no classes before 10am", False),  # too long
    ],
)
def test_what_counts_as_yes(text, resumes, model, demo):
    swap_3780(model)
    pending = load_state(SESSION).pending
    decision = resolve_pending(text, pending)
    assert (decision is not None) == resumes
    if decision:
        assert decision.intent == "refine_schedule"
        assert decision.message == "replace CS 3780 with a different course"
        assert decision.details.course_ids == ["CS 3780"]


def test_other_proven_causes_are_still_listed(model, monkeypatch):
    result = SolveResult(
        kind="infeasible",
        conflicts=["CS 4780 has no other section that fits.", "CS 4820 meets on Friday."],
    )
    monkeypatch.setattr(planning, "solve_with_checks", lambda *a: result)
    save_state(session.planned())
    model.route("refine_schedule", courses=["CS 4780"])
    model.replies = [call("solve_schedule", replace_sections=["CS 4780-001"]), say("Sorry.")]
    reply = service.handle_message(SESSION, "swap out the CS 4780 lecture").reply
    assert "No other section of CS 4780 fits" in reply and "- CS 4820 meets on Friday." in reply


def test_other_failures_keep_the_usual_question(model, monkeypatch):
    result = SolveResult(kind="infeasible", conflicts=["CS 4820 meets on Friday."])
    monkeypatch.setattr(planning, "solve_with_checks", lambda *a: result)
    save_state(session.planned())
    model.route("refine_schedule")
    model.replies = [call("solve_schedule", no_class_days=["Mon"]), say("Sorry.")]
    reply = service.handle_message(SESSION, "no Monday classes").reply
    assert reply.endswith("Which one could you relax?")
    assert load_state(SESSION).pending is None


# --- BR-29: U3's part of "nothing too heavy" (US-05)


def test_the_panel_shows_the_lower_credit_target():
    interpretation = Interpretation(
        credit_range=CreditRange(min=12, max=18, is_default=True),
        soft=SoftPreferences(credit_target=12, low_workload=True),
    )
    text = planner.describe(interpretation)
    assert "**Nice to have:** aim for 12 credits; a lighter workload" in text


def test_the_workload_penalty_weight_is_a_setting(monkeypatch):
    assert get_settings().workload_penalty_weight == 20
    monkeypatch.setenv("WORKLOAD_PENALTY_WEIGHT", "35")
    get_settings.cache_clear()
    assert get_settings().workload_penalty_weight == 35
