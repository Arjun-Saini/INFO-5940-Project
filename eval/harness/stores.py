"""What the suites run on: the real models, router, planner, solver and checker, with the FA26
catalog from `data/` loaded in memory the way the seed loads it, and sessions kept in memory.

This is how the live tests run too (`tests/fakes/catalog.py`), so no Postgres is needed. The
database itself is covered by the database tests.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, get_args

import pytest

from app.models.agent import AgentContext
from app.models.chat import Intent
from app.models.planning import ConstraintChanges
from app.state import SessionState, Turn
from tests.fakes import catalog
from tests.fakes.materials import Documents, Events
from tests.fakes.storage import Storage

# The demo student (demo script step 1) and request (step 2), as interpreted in the demo.
JORDAN = ["CS 1110", "CS 2110", "CS 2800", "CS 3110", "CS 3410",
          "MATH 1910", "MATH 1920", "MATH 2940"]  # fmt: skip
DEMO = "I need 2 ML electives and no Friday classes, and I also want to take CS 3700."


def prepare_environment() -> None:
    """Before settings are first read: Ollama on this machine, and no database password needed,
    because nothing connects to a database."""
    os.environ.setdefault("OLLAMA_HOST", "http://localhost:11434")
    os.environ.setdefault("POSTGRES_PASSWORD", "unused-by-the-evaluation")


@contextmanager
def in_memory() -> Iterator[Storage]:
    """The FA26 catalog and an in-memory session store, for the length of a suite."""
    storage = Storage()
    with pytest.MonkeyPatch.context() as patch:
        catalog.install(patch, real=True)
        storage.install(patch)
        documents = Documents()  # nothing uploaded
        documents.install(patch)
        Events(documents).install(patch)
        yield storage


@lru_cache
def _demo_schedules() -> tuple[Any, ...]:
    """The demo's interpretation and three schedules, from the real solver (deterministic)."""
    from app.agents import planner
    from app.models.planning import CreditRange, HardConstraints, Interpretation
    from app.tools import planning

    ml = planner.TopicDraft(phrase="ML electives", tag="ml", count=2)
    interpretation = Interpretation(
        hard=HardConstraints(no_days=["Fri"]),
        credit_range=CreditRange(min=12, max=18, is_default=True),
        topic_sets=[planner._topic_set(ml, [], JORDAN)],
        inclusions=["CS 3700"],
    )
    ctx = AgentContext(session_id="eval", completed_courses=JORDAN, interpretation=interpretation)
    result = planning.solve_with_checks(interpretation, ConstraintChanges(), ctx)
    return interpretation, tuple(result.schedules)


def session(
    session_id: str, around: str = "none", turns: list[list[str]] | None = None
) -> SessionState:
    """A session for a routing case: `none` (nothing planned), `proposed` (the demo's three
    schedules) or `kept` (schedule A kept), plus any recent turns."""
    state = SessionState(session_id=session_id, completed_courses=JORDAN)
    if around in ("proposed", "kept"):
        interpretation, schedules = _demo_schedules()
        state.interpretation = interpretation
        state.candidates = list(schedules)
        if around == "kept":
            state.active_schedule = schedules[0]
    state.turns = [Turn(user=user, assistant=assistant) for user, assistant in turns or []]
    return state


INTENTS: tuple[str, ...] = get_args(Intent)
