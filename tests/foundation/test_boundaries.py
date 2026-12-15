"""Dependency rules R1 to R12 (component-dependency.md)."""

from __future__ import annotations

import ast
import sys
import tomllib
from pathlib import Path

import pytest

from app.agents.materials import MATERIALS_SPEC
from app.agents.planner import ALL_SPECS, INTERPRET_SPEC, REFINE_SPEC

ROOT = Path(__file__).parents[2]
APP = ROOT / "app"
FILES = {".".join(p.relative_to(ROOT).with_suffix("").parts): p for p in sorted(APP.rglob("*.py"))}


def imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found |= {node.module} | {f"{node.module}.{alias.name}" for alias in node.names}
    return found


def importers(prefix: str) -> set[str]:
    return {
        name
        for name, path in FILES.items()
        if any(i == prefix or i.startswith(prefix + ".") for i in imports(path))
    }


def in_package(package: str) -> set[str]:
    return {name for name in FILES if name == package or name.startswith(package + ".")}


@pytest.mark.parametrize(
    "library, allowed",
    [
        ("ollama", {"app.llm"}),  # R2
        ("psycopg", in_package("app.db")),  # R3
        ("httpx", in_package("app.ingest.sources")),  # R9
        ("eval", set()),  # R8
        ("sentence_transformers", {"app.embeddings"}),
        ("streamlit", in_package("app.ui")),
        ("ortools", {"app.tools.solver"}),
        ("pymupdf", {"app.tools.uploads", "app.tools.documents"}),
        ("icalendar", {"app.tools.export"}),
    ],
)
def test_library_is_used_only_where_allowed(library, allowed):
    assert importers(library) <= allowed


@pytest.mark.parametrize(
    "package, banned",
    [
        ("app.tools", ["app.agents", "app.router", "app.service"]),  # R5
        ("app.agents", ["app.service"]),  # R6
    ],
)
def test_layers_do_not_import_upward(package, banned):
    for target in banned:
        assert not importers(target) & in_package(package)


def test_ui_imports_only_the_service_and_models():  # R1
    for name in in_package("app.ui"):
        ours = {i for i in imports(FILES[name]) if i.startswith("app.")}
        assert all(i.startswith(("app.service", "app.models", "app.ui")) for i in ours), name


def test_models_import_only_pydantic_and_the_standard_library():  # R10
    for name in in_package("app.models"):
        outside = {i for i in imports(FILES[name]) if not i.startswith(("app.models", "pydantic"))}
        assert all(i.split(".")[0] in sys.stdlib_module_names for i in outside), name


def test_prohibited_calls_are_absent():  # SECURITY-13, NFR-SEC-03
    for name, path in FILES.items():
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"eval", "exec", "print"}, name
        assert "pickle" not in imports(path), name


def test_pages_never_render_raw_html():  # SECURITY-05
    for name in in_package("app.ui"):
        assert "unsafe_allow_html" not in FILES[name].read_text(), name


def test_web_settings():  # SECURITY-04, SECURITY-09, TC-07
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert config["server"]["address"] == "localhost"
    assert config["server"]["enableXsrfProtection"] and config["server"]["enableCORS"]
    assert config["server"]["maxUploadSize"] == 20
    assert config["client"]["showErrorDetails"] == "none"
    # Both of these would contact the internet otherwise.
    assert config["browser"] == {"serverAddress": "localhost", "gatherUsageStats": False}


SPECS = [*ALL_SPECS, MATERIALS_SPEC]


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.name)
def test_tool_arguments_never_include_session_or_student_data(spec):  # R11
    banned = {"session_id", "completed_courses", "reported_equivalents", "active_course_ids"}
    for tool in spec.tools.values():
        assert not banned & set(tool.input_model.model_fields), tool.name
        assert tool.input_model.model_config["extra"] == "forbid", tool.name


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.name)
def test_every_tool_has_a_schema_the_model_can_read(spec):
    import ollama

    for tool in spec.tools.values():
        schema = tool.for_model()
        # What survives the client library is what the model sees.
        sent = ollama.Tool.model_validate(schema).function.parameters.properties or {}
        for name, prop in sent.items():
            assert prop.type, f"{tool.name}.{name} reaches the model without a type"


def test_interpret_stage_can_only_search():  # R12
    assert set(INTERPRET_SPEC.tools) == {"search_courses"}


def test_each_agent_has_the_tools_the_readme_lists():  # FR-AGT-04
    assert set(REFINE_SPEC.tools) == {
        "search_courses",
        "check_prereqs",
        "check_requirements",
        "solve_schedule",
    }
    assert set(MATERIALS_SPEC.tools) == {"search_materials", "extract_deadlines", "export_ics"}


def test_the_checker_is_independent():  # R4
    for name in imports(FILES["app.tools.checker"]):
        outside = name.split(".")[0] not in sys.stdlib_module_names
        assert name.startswith("app.models") or not outside, name


def test_the_running_app_does_not_import_ingestion():  # R7, once U1 adds it
    outside = set(FILES) - in_package("app.ingest")
    allowed = ("app.ingest.trust_gate", "app.ingest.seed")
    for name in outside:
        used = {i for i in imports(FILES[name]) if i.startswith("app.ingest.")}
        assert all(i.startswith(allowed) for i in used), name


def test_the_seed_never_reaches_the_model_prompts_or_the_web_adapter():
    reached, queue = set(), ["app.ingest.seed"]
    while queue:
        name = queue.pop()
        if name in FILES and name not in reached:
            reached.add(name)
            queue += imports(FILES[name])
    assert "app.ingest.trust_gate" in reached
    assert not reached & {"app.ingest.derive", "app.ingest.sources.class_roster", "app.llm"}
