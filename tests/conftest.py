from __future__ import annotations

import os

import pytest
from hypothesis import settings

from app import llm
from app.config import get_settings
from app.tracing import Trace
from tests.fakes import catalog
from tests.fakes.llm import FakeLLM
from tests.fakes.materials import Documents, Events, install_embeddings
from tests.fakes.planning import FakeSolver
from tests.fakes.storage import Storage

# A fixed seed, so a failure reproduces on every machine (PBT-08). Shrinking stays on.
# HYPOTHESIS_PROFILE=explore uses new random inputs and prints how to replay a failure.
settings.register_profile("fixed", derandomize=True, deadline=None)
settings.register_profile("explore", max_examples=500, print_blob=True, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "fixed"))

# Import-time default, so that property tests and plain helpers can read settings too.
os.environ["POSTGRES_PASSWORD"] = "for-tests"


@pytest.fixture(autouse=True)
def _environment(request, monkeypatch):
    """Known settings, and no real model or database unless the test asks for one."""
    is_live = request.node.get_closest_marker("live")
    if not is_live:
        monkeypatch.chdir(os.path.dirname(__file__))  # ignore the developer's .env

        def refuse():
            raise AssertionError("a unit test tried to call a real model")

        monkeypatch.setattr(llm, "_client", refuse)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def storage(request, monkeypatch) -> Storage:
    fake = Storage()
    if not request.node.get_closest_marker("db"):
        fake.install(monkeypatch)
        catalog.install(monkeypatch)
    return fake


@pytest.fixture(autouse=True)
def library(request, monkeypatch) -> Documents:
    """Uploaded documents, in memory. Empty unless the test adds some."""
    fake = Documents()
    if not request.node.get_closest_marker("db"):
        fake.install(monkeypatch)
    return fake


@pytest.fixture(autouse=True)
def events(request, library, monkeypatch) -> Events:
    """Deadlines, in memory."""
    fake = Events(library)
    if not request.node.get_closest_marker("db"):
        fake.install(monkeypatch)
    return fake


@pytest.fixture
def store(library, monkeypatch) -> Documents:
    """The same, for tests that search or upload: the embedding model is fake too."""
    install_embeddings(monkeypatch)
    return library


@pytest.fixture
def model(monkeypatch) -> FakeLLM:
    fake = FakeLLM()
    fake.install(monkeypatch)
    return fake


@pytest.fixture
def solver(monkeypatch) -> FakeSolver:
    fake = FakeSolver()
    fake.install(monkeypatch)
    return fake


@pytest.fixture
def trace() -> Trace:
    return Trace(session_id="test-session", action="test")
