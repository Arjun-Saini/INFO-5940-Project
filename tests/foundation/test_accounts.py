"""Accounts: sign-up, sign-in, password storage and lockout."""

from __future__ import annotations

import pytest

from app import accounts, service
from app.state import load_state, save_state
from tests.fakes import session

GOOD = "correct horse"


@pytest.fixture(autouse=True)
def _no_lockouts():
    accounts._failures.clear()
    yield
    accounts._failures.clear()


def test_sign_up_then_sign_in_gives_the_same_session(storage):
    made = service.sign_up("  Sophie ", GOOD, GOOD)
    assert made.username == "sophie"
    again = service.sign_in("SOPHIE", GOOD)
    assert again == made


def test_the_password_is_stored_only_as_a_salted_hash(storage):
    service.sign_up("ana", GOOD, GOOD)
    service.sign_up("ben", GOOD, GOOD)
    hashes = [a["password_hash"] for a in storage.accounts.values()]
    assert all(GOOD not in h and h.startswith("scrypt$") for h in hashes)
    assert hashes[0] != hashes[1]  # different salts


@pytest.mark.parametrize(
    "name, password, confirm, message",
    [
        ("ab", GOOD, GOOD, "Choose a username"),
        ("has space", GOOD, GOOD, "Choose a username"),
        ("ana", "short", "short", "Choose a password"),
        ("ana", GOOD, GOOD + "!", "don't match"),
    ],
)
def test_bad_sign_ups_are_explained(storage, name, password, confirm, message):
    with pytest.raises(service.UserFacingError, match=message):
        service.sign_up(name, password, confirm)
    assert not storage.accounts


def test_a_taken_username_is_refused(storage):
    service.sign_up("ana", GOOD, GOOD)
    with pytest.raises(service.UserFacingError, match="taken"):
        service.sign_up("ANA", GOOD, GOOD)


@pytest.mark.parametrize("name, password", [("ana", "wrong password"), ("nobody", GOOD)])
def test_a_wrong_password_and_an_unknown_name_get_the_same_answer(storage, name, password):
    service.sign_up("ana", GOOD, GOOD)
    with pytest.raises(service.UserFacingError) as error:
        service.sign_in(name, password)
    assert str(error.value) == accounts.WRONG


def test_too_many_failures_lock_the_username_for_a_while(storage):
    service.sign_up("ana", GOOD, GOOD)
    for _ in range(accounts.MAX_FAILURES):
        with pytest.raises(service.UserFacingError, match="don't match"):
            service.sign_in("ana", "wrong password")
    with pytest.raises(service.UserFacingError, match="Too many attempts"):
        service.sign_in("ana", GOOD)


def test_a_guest_can_keep_their_work_in_a_new_account(storage):
    state = session.planned()
    save_state(state)
    made = service.sign_up("ana", GOOD, GOOD, session_id=state.session_id)
    assert made.session_id == state.session_id
    assert service.sign_in("ana", GOOD).session_id == state.session_id
    assert load_state(made.session_id).candidates
    with pytest.raises(service.UserFacingError, match="already belongs"):
        service.sign_up("ben", GOOD, GOOD, session_id=state.session_id)


def test_the_conversation_comes_back(storage):
    state = session.new()
    state.append_turn(user="hello", assistant="hi there")
    save_state(state)
    assert service.conversation(state.session_id) == [("hello", "hi there")]
