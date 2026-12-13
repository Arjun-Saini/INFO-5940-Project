"""Routing suite (U3, requirements section 7): labeled messages through the real router.

Each case is a message, the session around it, the expected intent, the expected scope for
`ask_course_info`, and whether a clarifying question is expected. Only the router runs.
Target: at least 90% intent accuracy, with a confusion matrix and a review of clarifying
questions. The threshold analysis shows whether the 0.6 confidence threshold helps (FR-RTE-03).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import get_settings
from app.router import route_message
from app.tracing import Trace
from eval.harness.core import EvalConfig, SuiteResult, load_cases, timed
from eval.harness.stores import in_memory, session


class RoutingCase(BaseModel):
    id: str
    message: str = Field(min_length=1, max_length=2000)
    around: Literal["none", "proposed", "kept"] = "none"
    turns: list[list[str]] = Field(default_factory=list, max_length=6)
    intent: str | None  # None: only whether a question is asked is scored
    scope: Literal["catalog", "materials"] | None = None
    clarify: bool = False
    reviewed: bool = False
    note: str = ""


def run(config: EvalConfig) -> SuiteResult:
    result = SuiteResult("routing")
    confusion: Counter[str] = Counter()
    low = {"below threshold": 0, "right intent anyway": 0}
    threshold = get_settings().router_confidence_threshold
    with in_memory():
        for raw in load_cases("routing", config):
            case = RoutingCase.model_validate(raw)
            result.cases += 1
            result.unreviewed += not case.reviewed
            state = session(f"eval-routing-{case.id}", case.around, case.turns)
            trace = Trace(session_id=state.session_id, action="eval")
            with timed(result) as used:
                decision = route_message(case.message, state, trace=trace)
                used(trace.total_tokens)
            score(result, case, decision, confusion, low, threshold)
    result.extra["confusion (expected -> got)"] = dict(sorted(confusion.items()))
    result.extra["threshold"] = {"value": threshold, **low}
    return result


def score(
    result: SuiteResult,
    case: RoutingCase,
    decision: Any,
    confusion: Counter[str],
    low: dict[str, int],
    threshold: float,
) -> None:
    asked = bool(decision.clarifying_question)
    problems: dict[str, Any] = {}
    if case.intent is not None:
        right = decision.intent == case.intent
        confusion[f"{case.intent} -> {decision.intent}"] += 1
        result.count("intent accuracy", right)
        result.count(f"intent accuracy: {case.intent}", right)
        if not right:
            problems["intent"] = decision.intent
        if decision.confidence < threshold:
            low["below threshold"] += 1
            low["right intent anyway"] += right
    if case.scope is not None:
        right_scope = decision.details.scope == case.scope
        result.count("scope accuracy (ask_course_info)", right_scope)
        if not right_scope:
            problems["scope"] = decision.details.scope
    if case.clarify:
        result.count("clarifying question asked when expected", asked)
    else:
        result.count("no clarifying question when none expected", not asked)
    if asked != case.clarify:
        problems["asked"] = decision.clarifying_question
    if problems:
        result.fail(
            {"id": case.id},
            message=case.message,
            expected={"intent": case.intent, "scope": case.scope, "clarify": case.clarify},
            got=problems,
            confidence=decision.confidence,
        )
