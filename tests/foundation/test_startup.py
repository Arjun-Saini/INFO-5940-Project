"""Startup, embeddings and the placeholder page."""

from __future__ import annotations

from types import SimpleNamespace

import numpy
import psycopg
import pytest
from streamlit.testing.v1 import AppTest

from app import embeddings, startup
from app.config import get_settings
from app.db import connection, migrate
from app.db.connection import DatabaseUnavailableError
from app.models.chat import ChatResponse
from tests.foundation.test_boundaries import APP

# --- Startup


@pytest.fixture
def steps(monkeypatch) -> list[str]:
    done: list[str] = []
    monkeypatch.setattr(startup, "wait_until_ready", lambda timeout: done.append("wait"))
    monkeypatch.setattr(migrate, "run", lambda: done.append("migrate") or [])
    monkeypatch.setattr(startup, "load_courses", lambda: done.append("load"))
    return done


def test_startup_runs_its_steps_in_order(steps):
    assert startup.prepare() == 0
    assert steps == ["wait", "migrate", "load"]


def test_startup_stops_on_the_placeholder_password(steps, monkeypatch, caplog):
    monkeypatch.setenv("POSTGRES_PASSWORD", "change-me")
    get_settings.cache_clear()
    assert startup.main() == 1
    assert steps == []
    assert "Set your own POSTGRES_PASSWORD" in caplog.text


def test_startup_stops_without_a_database(steps, monkeypatch):
    def never(timeout):
        raise DatabaseUnavailableError("no database")

    monkeypatch.setattr(startup, "wait_until_ready", never)
    assert startup.main() == 1
    assert steps == []


def test_startup_stops_on_invalid_course_data(steps, monkeypatch):
    def invalid():
        raise ValueError("bad record")

    monkeypatch.setattr(startup, "load_courses", invalid)
    with pytest.raises(ValueError):
        startup.main()


def test_waiting_for_the_database_gives_up(monkeypatch):
    attempts = []

    def refuse(*args, **kwargs):
        attempts.append(1)
        raise psycopg.OperationalError("password=hunter2")

    monkeypatch.setattr(connection.psycopg, "connect", refuse)
    monkeypatch.setattr(connection.time, "sleep", lambda s: None)
    with pytest.raises(DatabaseUnavailableError) as caught:
        connection.wait_until_ready(0.01)
    assert attempts
    assert "hunter2" not in str(caught.value)


# --- Embeddings


@pytest.fixture
def encoder(monkeypatch) -> list[list[str]]:
    seen: list[list[str]] = []

    def encode(texts, **options):
        assert options["normalize_embeddings"]
        seen.append(texts)
        return numpy.ones((len(texts), embeddings.DIMENSIONS), dtype="float32")

    monkeypatch.setattr(embeddings, "_model", lambda: SimpleNamespace(encode=encode))
    return seen


def test_only_queries_get_the_instruction(encoder):
    assert len(embeddings.embed_passages(["a", "b"])) == 2
    query = embeddings.embed_query("late policy")
    assert len(query) == embeddings.DIMENSIONS and type(query[0]) is float
    assert encoder == [["a", "b"], [embeddings._QUERY_INSTRUCTION + "late policy"]]


def test_no_passages_need_no_model(encoder):
    assert embeddings.embed_passages([]) == []
    assert encoder == []


def test_a_missing_model_says_how_to_get_it(monkeypatch):
    def not_found(**options):
        assert options == {"download": False}
        raise OSError("not in the cache")

    monkeypatch.setattr(embeddings, "_load", not_found)
    embeddings._model.cache_clear()
    with pytest.raises(embeddings.EmbeddingModelMissingError, match="python -m app.embeddings"):
        embeddings.embed_query("x")


# --- The placeholder page


def test_the_page_sends_a_message_and_shows_the_reply_as_text(monkeypatch):
    sent = []

    def reply(session_id, text):
        sent.append((session_id, text))
        return ChatResponse(trace_id="t", intent="out_of_scope", reply="<b>hi</b> ![x](http://x)")

    monkeypatch.setattr("app.service.handle_message", reply)
    page = AppTest.from_file(str(APP / "ui" / "chat.py"), default_timeout=20).run()
    page.chat_input(key="chat-message-input").set_value("hello").run()
    page.chat_input(key="chat-message-input").set_value("again").run()

    assert not page.exception
    assert [text for _, text in sent] == ["hello", "again"]
    assert len({session for session, _ in sent}) == 1  # one session per page
    assert page.chat_message[1].text[0].value == "<b>hi</b> ![x](http://x)"
    assert not page.chat_message[1].markdown
