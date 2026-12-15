"""Runs the real pages with Streamlit's test tool, on the real service and the in-memory fakes."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.models.chat import ChatResponse
from app.state import save_state
from tests.fakes.session import SESSION

CHAT = str(Path(__file__).parents[2] / "app" / "ui" / "chat.py")


def _deadlines() -> None:
    """The Deadline review page alone: the test tool cannot switch pages of st.navigation."""
    from app.ui import deadlines
    from app.ui.session import guarded, store

    guarded(lambda: deadlines.show(store()))


def _start(page: AppTest, state) -> AppTest:
    from app.ui.session import Store

    if state:
        save_state(state)
    page.session_state["store"] = Store(session_id=SESSION)
    page.run()
    assert not page.exception
    return page


def chat(state=None) -> AppTest:
    return _start(AppTest.from_file(CHAT, default_timeout=30), state)


def deadlines(state=None) -> AppTest:
    return _start(AppTest.from_function(_deadlines, default_timeout=30), state)


def send(page: AppTest, message: str) -> AppTest:
    page.chat_input(key="chat-message-input").set_value(message).run()
    assert not page.exception
    return page


def click(page: AppTest, key: str) -> AppTest:
    page.button(key=key).click().run()
    assert not page.exception
    return page


def shown(page: AppTest) -> str:
    """Every text on the page, without Markdown escapes and invisible characters."""
    blocks = [
        e.value
        for kind in ("markdown", "caption", "error", "warning", "info", "success", "subheader")
        for e in getattr(page, kind)
    ]
    blocks += [e.label for e in page.expander]
    return "\n".join(map(str, blocks)).replace("\\", "").replace("⁠", "")


def answer(reply: str = "ok", **fields) -> ChatResponse:
    return ChatResponse(trace_id="t", intent="ask_course_info", reply=reply, **fields)
