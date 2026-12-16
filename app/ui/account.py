"""Signing in, signing up, continuing as a guest, and logging out.

A signed-in student's Store uses their account's session, so everything they saved comes back.
A guest gets a new session, which is lost when the tab closes, as before accounts existed.
"""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from app import service
from app.models.accounts import Account
from app.models.chat import ChatResponse
from app.ui import text, theme
from app.ui.session import Store

NAME = "account"  # the signed-in username; absent for a guest


NO_NETID = "Pick any name. Don't use your NetID."  # FR-ACC-01, NFR-SEC-16


def gate() -> bool:
    """True once the student has signed in or chosen to continue as a guest."""
    if "store" in st.session_state:
        return True
    _screen()
    return False


def username() -> str | None:
    name: str | None = st.session_state.get(NAME)
    return name


def log_out() -> None:
    """Forget everything about this browser session but the theme."""
    for key in list(st.session_state):
        if key != theme.KEY:
            del st.session_state[key]


def _enter(account: Account | None) -> None:
    if account is None:
        st.session_state["store"] = Store()
        return
    st.session_state["store"] = Store(session_id=account.session_id, history=_history(account))
    st.session_state[NAME] = account.username


def _history(account: Account) -> list[str | ChatResponse]:
    """The saved turns, shown as plain answers (their citations and buttons are not kept)."""
    try:
        turns = service.conversation(account.session_id)
    except service.UserFacingError:
        return []
    history: list[str | ChatResponse] = []
    for user, assistant in turns:
        history += [user, ChatResponse(trace_id="", intent="out_of_scope", reply=assistant)]
    return history


def _screen() -> None:
    with st.container(key="signin"):
        st.html(
            '<div class="cp-hero cp-signin-hero"><div class="cp-logo">CP</div>'
            "<h1>Welcome to CoursePilot</h1>"
            "<p>Sign in to keep your completed courses, schedules, syllabi and deadlines between "
            "visits. Everything stays in the database on this computer.</p></div>"
        )
        sign_in, sign_up = st.tabs(["Sign in", "Create account"])
        with sign_in, st.form("signin-form", border=False):
            name = st.text_input("Username", key="signin-name", autocomplete="username")
            password = st.text_input(
                "Password", type="password", key="signin-password",
                autocomplete="current-password",
            )  # fmt: skip
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                _attempt(lambda: service.sign_in(name, password))
        with sign_up, st.form("signup-form", border=False):
            name = st.text_input(
                "Username", key="signup-name", autocomplete="username",
                help="3 to 32 letters, digits, dots, dashes or underscores.",
            )  # fmt: skip
            st.caption(NO_NETID)
            password = st.text_input(
                "Password", type="password", key="signup-password",
                autocomplete="new-password", help="At least 8 characters.",
            )  # fmt: skip
            confirm = st.text_input(
                "Password again", type="password", key="signup-confirm",
                autocomplete="new-password",
            )  # fmt: skip
            if st.form_submit_button("Create account", type="primary", width="stretch"):
                _attempt(lambda: service.sign_up(name, password, confirm))
        st.html('<div class="cp-or"><span>or</span></div>')
        if st.button("Continue as guest", key="signin-guest", width="stretch"):
            _enter(None)
            st.rerun()
        st.caption("As a guest, nothing is saved after you close this tab.")


def _attempt(action: Callable[[], Account]) -> None:
    try:
        account = action()
    except service.UserFacingError as exc:
        st.error(text.plain(str(exc)))
        return
    _enter(account)
    st.rerun()


# --- In the rail -------------------------------------------------------------------------------


def rail(page: Store) -> None:
    name = username()
    label = (name if len(name) <= 18 else name[:17] + "…") if name else "Guest"
    with st.popover(
        label, icon=":material/account_circle:", key="rail-account",
        help="Your account" if name else "Using CoursePilot as a guest",
    ):  # fmt: skip
        if name:
            st.markdown(f"##### Signed in as {text.plain(name)}")
            st.caption(
                "Your completed courses, schedules, syllabi and deadlines are saved to this "
                "account, in the database on this computer."
            )
            if st.button("Log out", key="account-logout", icon=":material/logout:"):
                log_out()
                st.rerun()
            return
        st.markdown("##### You're a guest")
        st.caption(
            "Nothing is saved after you close this tab. Create an account to keep what you've "
            "done so far."
        )
        with st.form("keep-form", border=False):
            new = st.text_input("Username", key="keep-name", autocomplete="username")
            st.caption(NO_NETID)
            password = st.text_input(
                "Password", type="password", key="keep-password", autocomplete="new-password",
                help="At least 8 characters.",
            )  # fmt: skip
            confirm = st.text_input(
                "Password again", type="password", key="keep-confirm",
                autocomplete="new-password",
            )  # fmt: skip
            if st.form_submit_button("Create account and keep my work", type="primary"):
                _keep(page, new, password, confirm)
        if st.button("Sign in to another account", key="account-signin"):
            log_out()
            st.rerun()


def _keep(page: Store, name: str, password: str, confirm: str) -> None:
    """Make an account that takes over this guest session, with everything in it."""
    try:
        account = service.sign_up(name, password, confirm, session_id=page.session_id)
    except service.UserFacingError as exc:
        st.error(text.plain(str(exc)))
        return
    st.session_state[NAME] = account.username
    st.rerun()
