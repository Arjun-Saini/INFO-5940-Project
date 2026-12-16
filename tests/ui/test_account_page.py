"""The sign-in screen, guests, and logging out."""

from __future__ import annotations

from streamlit.testing.v1 import AppTest

from app import accounts, service
from app.ui.session import Store
from tests.ui.page import CHAT, click

GOOD = "correct horse"


def fresh() -> AppTest:
    accounts._failures.clear()
    page = AppTest.from_file(CHAT, default_timeout=30)
    page.run()
    assert not page.exception
    return page


def test_a_new_visit_starts_at_sign_in_and_shows_no_data(storage):
    page = fresh()
    assert "store" not in page.session_state
    assert page.button(key="signin-guest")
    assert not page.get("chat_input")


def test_a_guest_gets_a_session_of_their_own(storage):
    page = click(fresh(), "signin-guest")
    assert isinstance(page.session_state["store"], Store)
    assert page.chat_input(key="chat-message-input")


def test_creating_an_account_signs_in_and_logging_out_forgets_it(storage):
    page = fresh()
    page.text_input(key="signup-name").set_value("ana")
    page.text_input(key="signup-password").set_value(GOOD)
    page.text_input(key="signup-confirm").set_value(GOOD)
    page.button(key="FormSubmitter:signup-form-Create account").click().run()
    account = service.sign_in("ana", GOOD)
    assert page.session_state["store"].session_id == account.session_id
    assert page.session_state["account"] == "ana"
    click(page, "account-logout")
    assert "store" not in page.session_state and "account" not in page.session_state


def test_signing_in_brings_back_the_conversation(storage):
    account = service.sign_up("ana", GOOD, GOOD)
    from app.state import load_state, save_state

    state = load_state(account.session_id)
    state.append_turn(user="late policy?", assistant="48 hours")
    save_state(state)
    page = fresh()
    page.text_input(key="signin-name").set_value("ana")
    page.text_input(key="signin-password").set_value(GOOD)
    page.button(key="FormSubmitter:signin-form-Sign in").click().run()
    assert page.session_state["store"].session_id == account.session_id
    assert [m.name for m in page.chat_message] == ["user", "assistant"]


def test_a_wrong_password_is_explained_and_nothing_opens(storage):
    service.sign_up("ana", GOOD, GOOD)
    page = fresh()
    page.text_input(key="signin-name").set_value("ana")
    page.text_input(key="signin-password").set_value("not it at all")
    page.button(key="FormSubmitter:signin-form-Sign in").click().run()
    assert "match" in page.error[0].value and "store" not in page.session_state


def test_the_rail_shows_on_the_sign_in_screen_with_the_record_waiting(storage):
    page = fresh()
    assert page.sidebar.button(key="theme-dark")
    assert page.button(key="rail-record-off").disabled
    assert page.button(key="rail-courses-off").disabled


def test_the_theme_can_be_chosen_before_signing_in(storage):
    page = fresh()
    assert page.sidebar.button(key="theme-dark")
    click(page, "theme-dark")
    assert page.session_state["cp-theme"] == "Academic Dark"
    assert "store" not in page.session_state


def test_both_sign_up_forms_say_not_to_use_a_netid(storage):  # FR-ACC-01, NFR-SEC-16
    from app.ui.account import NO_NETID

    page = fresh()
    assert NO_NETID in [c.value for c in page.caption]
    page = click(fresh(), "signin-guest")
    assert NO_NETID in [c.value for c in page.caption]  # the guest's "keep my work" form
