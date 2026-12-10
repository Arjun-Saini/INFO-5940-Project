"""Talk to the router and agents in a terminal, with real models.

    uv run python -m tests.live.chat

Needs Ollama with the two models. Does not need Postgres. Courses come from the test catalog and
schedules from a stand-in solver, so neither is real.
"""

from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("POSTGRES_PASSWORD", "not-used-here")
os.environ.setdefault("OLLAMA_HOST", "http://localhost:11434")

from app import service  # noqa: E402
from app.errors import UserFacingError  # noqa: E402
from app.models.planning import Schedule  # noqa: E402
from app.tracing import get_logger  # noqa: E402
from tests.fakes import catalog  # noqa: E402
from tests.fakes.planning import FakeSolver  # noqa: E402
from tests.fakes.storage import Storage  # noqa: E402

SESSION = "terminal"

HELP = """\
Type a message, or:
  /find              build schedules from the last plan (the "Find schedules" button)
  /keep A            keep schedule A, B or C
  /done CS 2110, MATH 1920   set your completed courses
  /help, /quit

Try:  I need 2 ML electives and no Friday classes, and I also want to take CS 4820.
      /find   then   /keep A   then   swap out the 8am
      What are the prereqs for CS 4780?
      What's the late policy for CS 4780?
"""


def show(schedules: list[Schedule]) -> None:
    for schedule in schedules:
        print(f"\n  Schedule {schedule.label} ({schedule.credits:g} credits)")
        for section in schedule.sections:
            print(f"    {section.describe()}")
        for condition in schedule.conditions:
            print(f"    To confirm: {condition.course_id}: {condition.reason}")


def trace_line(storage: Storage) -> str:
    data = storage.traces[-1]["data"]
    tools = [
        f"{s['name']}{' (' + s['error'] + ')' if s['error'] else ''}"
        for s in data["spans"]
        if s["kind"] == "tool"
    ]
    route = next((s["attrs"] for s in data["spans"] if s["name"] == "route_message"), {})
    return (
        f"[intent {data['intent']} · confidence {route.get('confidence', '-')} · "
        f"agent {data['agent'] or '-'} · tools {', '.join(tools) or '-'} · "
        f"{data['total_latency_ms'] / 1000:.1f}s]"
    )


def command(line: str) -> None:
    name, _, rest = line.partition(" ")
    if name == "/find":
        interpretation = service.get_session(SESSION).interpretation
        if interpretation is None:
            print("Describe the schedule you want first.")
            return
        plan = service.solve_confirmed(SESSION, interpretation)
        print(plan.reply)
        show(plan.result.schedules)
    elif name == "/keep":
        kept = service.keep_schedule(SESSION, rest.strip().upper()).active_schedule
        print(f"Kept. Your courses: {', '.join(kept.course_ids) if kept else '-'}")
    elif name == "/done":
        done = [c.strip() for c in rest.split(",") if c.strip()]
        saved = service.set_completed_courses(SESSION, done, [])
        print(f"Completed: {', '.join(saved.completed_courses) or 'none'}")
    else:
        print(HELP)


def main() -> int:
    get_logger("chat")  # attach the handler, then quiet it: the trace line says enough
    get_logger("chat").parent.setLevel("CRITICAL")  # type: ignore[union-attr]
    storage = Storage()
    with pytest.MonkeyPatch.context() as patch:
        storage.install(patch)
        catalog.install(patch)
        FakeSolver().install(patch)
        print(HELP)
        while True:
            try:
                line = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                return 0
            if line == "/quit":
                return 0
            try:
                if line.startswith("/"):
                    command(line)
                elif line:
                    response = service.handle_message(SESSION, line)
                    print(f"\n{response.reply}")
                    if response.verified is False:
                        print("(could not verify from your materials)")
                    show(response.schedules)
                    print(trace_line(storage) if response.trace_id else "")
            except UserFacingError as exc:
                print(exc)


if __name__ == "__main__":
    sys.exit(main())
