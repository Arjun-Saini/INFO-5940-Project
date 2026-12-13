"""Session-memory suite (U3, requirements section 7): scripted conversations through app.service.

Each case is a conversation of steps: chat messages and the buttons the UI will have (completed
courses, find schedules, keep, pin, exclude). After every step, the parts of the session state the
step names are compared with what is expected, including the handoff from planning to materials
and the running summary. A step counts as matched only if every expectation holds.
"""

from __future__ import annotations

import re
from datetime import time
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app import service
from app.errors import UserFacingError
from app.models.planning import ConstraintChanges
from app.state import SessionState, load_state
from eval.harness.core import EvalConfig, SuiteResult, load_cases, timed, tokens_in
from eval.harness.stores import in_memory

KNOWN = {
    "intent", "asks", "agent", "reply_contains", "pending", "completed", "no_days",
    "earliest_start", "latest_end", "inclusions", "inclusions_include", "exclusions_include",
    "credit_range", "topic", "has_schedules", "schedules_include", "schedules_exclude", "active",
    "active_includes", "active_unchanged", "candidates_unchanged", "summary", "turns_at_most",
    "error",
}  # fmt: skip


class Step(BaseModel):
    do: Literal["completed", "say", "find", "keep", "pin", "exclude"]
    text: str = Field("", max_length=2000)  # say
    courses: list[str] = Field(default_factory=list)  # completed
    label: str = ""  # keep
    course: str = ""  # pin, exclude
    expect: dict[str, Any] = Field(default_factory=dict)

    @field_validator("expect")
    @classmethod
    def _known(cls, expect: dict[str, Any]) -> dict[str, Any]:
        if unknown := set(expect) - KNOWN:
            raise ValueError(f"unknown expectations {sorted(unknown)}; known: {sorted(KNOWN)}")
        return expect


class Conversation(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9-]{1,40}$")
    title: str = ""
    steps: list[Step] = Field(min_length=1)
    reviewed: bool = False


def run(config: EvalConfig) -> SuiteResult:
    result = SuiteResult("session_memory")
    with in_memory() as storage:
        for raw in load_cases("session_memory", config):
            conversation = Conversation.model_validate(raw)
            result.cases += 1
            result.unreviewed += not conversation.reviewed
            _run(conversation, result, storage)
    return result


def _run(conversation: Conversation, result: SuiteResult, storage: Any) -> None:
    session_id = f"eval-memory-{conversation.id}"
    before = load_state(session_id)
    for number, step in enumerate(conversation.steps, start=1):
        traces_before = len(storage.traces)
        with timed(result) as used:
            outcome = _do(step, session_id)
            used(sum(tokens_in(t["data"]) for t in storage.traces[traces_before:]))
        after = load_state(session_id)
        agent = storage.traces[-1]["agent"] if len(storage.traces) > traces_before else None
        wrong = {
            key: {"expected": expected, "got": got}
            for key, expected in step.expect.items()
            if not _holds(key, expected, got := _actual(key, outcome, after, before, agent))
        }
        result.count("steps whose state matched", not wrong)
        for key in step.expect:
            result.count(f"expectation: {key}", key not in wrong)
        if wrong:
            result.fail(
                {"id": f"{conversation.id} step {number}"},
                step=step.model_dump(exclude={"expect"}, exclude_defaults=True),
                wrong=wrong,
            )
        before = after


def _do(step: Step, session_id: str) -> dict[str, Any]:
    """Run one step. Returns what the response said, for the expectations about it."""
    try:
        match step.do:
            case "completed":
                service.set_completed_courses(session_id, step.courses, [])
                return {}
            case "say":
                response = service.handle_message(session_id, step.text)
                return {
                    "intent": response.intent,
                    "reply": response.reply,
                    "asks": bool(response.clarifying_question),
                    "error": response.error,
                }
            case "find":
                interpretation = load_state(session_id).interpretation
                if interpretation is None:
                    return {"error": True, "reply": "nothing to solve"}
                return {"reply": service.solve_confirmed(session_id, interpretation).reply}
            case "keep":
                service.keep_schedule(session_id, step.label)
                return {}
            case "pin" | "exclude":
                changes = ConstraintChanges(**{step.do: [step.course]})
                return {"reply": service.apply_changes(session_id, changes).reply}
    except UserFacingError as exc:
        return {"error": True, "reply": str(exc)}
    return {}


def _ids(schedule: Any) -> list[str]:
    return sorted(schedule.course_ids) if schedule else []


def _actual(
    key: str, outcome: dict[str, Any], after: SessionState, before: SessionState, agent: str | None
) -> Any:
    interpretation = after.interpretation
    hard = interpretation.hard if interpretation else None
    match key:
        case "intent" | "asks" | "error":
            return outcome.get(key, False if key != "intent" else None)
        case "reply_contains":
            return outcome.get("reply", "")
        case "agent":
            return agent
        case "pending":
            return after.pending is not None
        case "completed":
            return after.completed_courses
        case "no_days":
            return hard.no_days if hard else []
        case "earliest_start" | "latest_end":
            value: time | None = getattr(hard, key) if hard else None
            return value.strftime("%H:%M") if value else None
        case "inclusions" | "inclusions_include":
            return interpretation.inclusions if interpretation else []
        case "exclusions_include":
            return interpretation.exclusions if interpretation else []
        case "credit_range":
            return [interpretation.credit_range.min, interpretation.credit_range.max] if (
                interpretation
            ) else None  # fmt: skip
        case "topic":
            return [[t.tag, t.count] for t in interpretation.topic_sets] if interpretation else []
        case "has_schedules":
            return bool(after.candidates)
        case "schedules_include" | "schedules_exclude":
            return [_ids(s) for s in after.candidates]
        case "active" | "active_includes":
            return _ids(after.active_schedule) or None
        case "active_unchanged":
            return _ids(after.active_schedule) == _ids(before.active_schedule)
        case "candidates_unchanged":
            return [_ids(s) for s in after.candidates] == [_ids(s) for s in before.candidates]
        case "summary":
            return bool(after.summary)
        case "turns_at_most":
            return len(after.turns)
    raise ValueError(f"unknown expectation {key!r}; known: {sorted(KNOWN)}")


def _holds(key: str, expected: Any, got: Any) -> bool:
    match key:
        case "reply_contains":
            return re.sub(r"\s+", " ", str(expected)).lower() in re.sub(r"\s+", " ", got).lower()
        case "inclusions_include" | "exclusions_include":
            return bool(set(expected) <= set(got))
        case "schedules_include":
            return bool(got) and all(expected in courses for courses in got)
        case "schedules_exclude":
            return all(expected not in courses for courses in got)
        case "active":
            return bool(got == (sorted(expected) if expected else None))
        case "active_includes":
            return bool(got) and expected in got
        case "turns_at_most":
            return bool(got <= expected)
        case "credit_range":
            return got is not None and [float(x) for x in got] == [float(x) for x in expected]
    return bool(got == expected)
