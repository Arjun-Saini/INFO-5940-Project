"""How CoursePilot fits together: four steps, each marked done, next or to do.

Shown where a student is likely to wonder what to do: on the first screen and on an empty
Deadline review. The text is fixed; only the marks depend on the session.
"""

from __future__ import annotations

import html
from typing import Literal

import streamlit as st

from app.ui.session import Store

Mark = Literal["done", "next", "todo"]
# Title, where it happens (an icon and the name the rail shows), and what to do there.
STEPS = (
    (
        "Add the courses you've completed",
        ("school", "Completed"),
        "Optional, but it lets CoursePilot check prerequisites for you.",
    ),
    (
        "Ask for a plan and keep a schedule",
        ("calendar_month", "Plan"),
        "Describe what you want, compare Schedules A, B and C, then choose Keep.",
    ),
    (
        "Upload a syllabus",
        ("description", "Syllabi"),
        "Add a PDF for a course in your kept schedule. Then you can ask about it in the chat.",
    ),
    (
        "Review and export deadlines",
        ("event_available", "Deadlines"),
        "Confirm or correct each date, then download an .ics file for your calendar.",
    ),
)


def marks(page: Store) -> list[Mark]:
    snapshot = page.snapshot
    done = [
        bool(snapshot.completed_courses or snapshot.reported_equivalents),
        snapshot.active_schedule is not None,
        bool(snapshot.active_schedule and page.documents),
        False,  # never finished: new deadlines can always come
    ]
    # The first optional step is never the one to do next.
    first = next((i for i in range(1, len(done)) if not done[i]), None)
    return ["done" if d else "next" if i == first else "todo" for i, d in enumerate(done)]


def show(page: Store, title: str = "How CoursePilot works") -> None:
    cards = []
    for number, ((name, (icon, where), what), mark) in enumerate(
        zip(STEPS, marks(page), strict=True), start=1
    ):
        badge = {"done": "Done", "next": "Next", "todo": ""}[mark]
        cards.append(
            f'<li class="cp-step cp-step-{mark}">'
            f'<div class="cp-step-top"><span class="cp-step-num">{number}</span>'
            + (f'<span class="cp-step-badge">{badge}</span>' if badge else "")
            + f'</div><div class="cp-step-name">{html.escape(name)}</div>'
            f'<div class="cp-step-what">{html.escape(what)}</div>'
            f'<div class="cp-step-where"><span class="cp-icon" aria-hidden="true">{icon}</span>'
            f"{html.escape(where)} in the left bar</div></li>"
        )
    st.html(
        f'<section class="cp-guide" aria-label="{html.escape(title)}">'
        f'<div class="cp-guide-title">{html.escape(title)}</div>'
        f'<ol class="cp-steps">{"".join(cards)}</ol></section>'
    )
