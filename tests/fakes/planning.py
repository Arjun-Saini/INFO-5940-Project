"""A stand-in solver that returns canned schedules from the fixture catalog."""

from __future__ import annotations

import pytest

from app.models.agent import ToolFailure
from app.models.planning import Condition, Schedule, SolveResult
from app.tools import planning
from tests.fakes.catalog import section


def schedule(label: str, *section_ids: str, conditions=()) -> Schedule:
    sections = [section(s) for s in section_ids]
    return Schedule(
        label=label,
        sections=sections,
        credits=4 * len({s.course_id for s in sections}),
        conditions=list(conditions),
    )


CONFIRM_4782 = Condition(
    course_id="CS 4782",
    rule_text="CS 4780 or permission of instructor",
    source_text="CS 4780 or permission of instructor",
    reason="wording not expressible: 'permission of instructor'",
)


def canned() -> list[Schedule]:
    return [
        schedule("A", "CS 4780-001", "CS 4740-001", "CS 4820-001"),
        schedule("B", "CS 4780-002", "CS 4782-001", "CS 4820-001", conditions=[CONFIRM_4782]),
        schedule("C", "CS 4740-001", "CS 4782-001", "CS 4820-001", conditions=[CONFIRM_4782]),
    ]


def unavailable(*_):
    """A solver that is not there, for tests of what the student is told."""
    raise ToolFailure("unavailable", "Building schedules isn't available yet.")


class FakeSolver:
    """Swaps CS 4780-001 for 002 when asked. Otherwise returns the same three schedules."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.result: SolveResult | None = None

    def solve(self, interpretation, changes, ctx) -> SolveResult:
        self.calls.append((interpretation, changes, ctx))
        if self.result:
            return self.result
        if "CS 4780-001" in changes.replace_sections:
            swapped = schedule("A", "CS 4780-002", "CS 4740-001", "CS 4820-001")
            return SolveResult(kind="schedules", schedules=[swapped])
        return SolveResult(kind="schedules", schedules=canned())

    def install(self, patch: pytest.MonkeyPatch) -> None:
        patch.setattr(planning, "solve_with_checks", self.solve)


class Watched:
    """The real solver, recording what it was asked."""

    def __init__(self, real) -> None:
        self.real, self.calls = real, []

    def __call__(self, interpretation, changes, ctx) -> SolveResult:
        self.calls.append((interpretation, changes, ctx))
        return self.real(interpretation, changes, ctx)
