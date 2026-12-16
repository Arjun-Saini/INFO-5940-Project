"""What one browser session keeps between page runs (plan decision D5).

Streamlit runs the page again on every click, and stops a run that is still working if the student
clicks something else. So results go into a plain object that is fetched before the work starts:
storing them needs no Streamlit call, and a slow answer is never lost.
"""

from __future__ import annotations

import logging
import threading
import traceback
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

import streamlit as st

from app import service
from app.models.chat import ChatResponse, SessionSnapshot
from app.models.courses import CourseCatalog
from app.models.events import IcsFile, NothingToExport, ReviewRow
from app.models.materials import DocumentMeta
from app.models.planning import CourseDetails, SectionGroup
from app.models.workload import WeekLoad
from app.ui import text

Place = Literal["sidebar", "upload", "plan", "deadlines"]


@dataclass
class Store:
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    history: list[str | ChatResponse] = field(default_factory=list)  # a str is the student's
    notices: dict[Place, tuple[str, str]] = field(default_factory=dict)
    # Why the schedules on screen no longer match what was asked, if they don't.
    outdated: str | None = None
    # What the student is looking at. The plan folds away while they chat (G5).
    focus: Literal["chat", "plan"] = "plan"
    # Read once, then again after a change. None or missing means "read it".
    _snapshot: SessionSnapshot | None = None
    _catalog: CourseCatalog | None = None
    _documents: list[DocumentMeta] | None = None
    details: dict[str, CourseDetails] = field(default_factory=dict)
    # A course's section choices, by the kept sections they were read for (US-26).
    choices: dict[tuple[str, frozenset[str]], list[SectionGroup]] = field(default_factory=dict)
    reviews: dict[str, list[ReviewRow]] = field(default_factory=dict)
    export: IcsFile | NothingToExport | None = None
    week: WeekLoad | None = None  # the next seven days, read again after any change
    # Questions being answered, also by a run the student has left (G8).
    waiting: list[str] = field(default_factory=list)
    # Held by an action that changes the session. The service saves the whole session when an
    # action ends, so two at once would undo each other's changes (G9).
    turn: threading.RLock = field(default_factory=threading.RLock)

    @property
    def snapshot(self) -> SessionSnapshot:
        if self._snapshot is None:
            self._snapshot = service.get_session(self.session_id)
        return self._snapshot

    @snapshot.setter
    def snapshot(self, value: SessionSnapshot | None) -> None:
        self._snapshot = value

    @property
    def catalog(self) -> CourseCatalog:
        if self._catalog is None:
            self._catalog = service.list_courses(self.session_id)
        return self._catalog

    @property
    def documents(self) -> list[DocumentMeta]:
        if self._documents is None:
            self._documents = service.list_documents(self.session_id)
        return self._documents

    def title(self, course_id: str) -> str:
        return next((c.title or "" for c in self.catalog.courses if c.course_id == course_id), "")

    def materials_changed(self) -> None:
        """Documents or deadlines may differ from what was read."""
        self._documents, self.export, self.week = None, None, None
        self.reviews.clear()

    def attempt[T](self, place: Place, action: Callable[[], T]) -> T | None:
        """Run a service action. If it fails, its message is shown at `place` on the next run."""
        if self.waiting:
            st.toast("CoursePilot is finishing your last question. This comes next.")
        try:
            with self.turn:
                return action()
        except service.UserFacingError as exc:
            self.notices[place] = ("error", str(exc))
            return None


def store() -> Store:
    if "store" not in st.session_state:
        st.session_state["store"] = Store()
    found: Store = st.session_state["store"]
    return found


def show_notice(store: Store, place: Place) -> None:
    if notice := store.notices.pop(place, None):
        kind, message = notice
        (st.error if kind == "error" else st.success)(text.plain(message))


def seed(prefix: str, marker: object, values: dict[str, Any]) -> None:
    """Fill in a group of fields when what they edit has changed, or when the student comes back
    from the other page. Otherwise the student's own edits stay."""
    name = f"{prefix}-seed"
    if st.session_state.get(name) != marker or any(key not in st.session_state for key in values):
        st.session_state[name] = marker
        st.session_state.update(values)


def guarded(page: Callable[[], None]) -> None:
    """Show a page. An error it does not handle is logged, and the student sees a plain message
    (NFR-SEC-15). Streamlit's own control flow is not an Exception, so it passes through."""
    try:
        page()
    except service.UserFacingError as exc:
        st.error(text.plain(str(exc)))
    except Exception as exc:
        # Frames only: an exception's message can hold student or document text.
        frames = "".join(traceback.format_tb(exc.__traceback__))
        logging.getLogger("coursepilot.ui").error("%s\n%s", type(exc).__name__, frames)
        st.error("Something went wrong. Please try again.")
