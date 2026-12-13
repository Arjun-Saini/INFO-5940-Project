"""The real data files in data/. They are in a public repository, and the app starts from them."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.config import get_settings
from app.ingest import cache, derive, prereq_status
from app.ingest.cache import CourseDerivations

DATA = Path(__file__).parents[2] / "data"
TERMS = sorted(p.stem for p in (DATA / "catalog").glob("*.json"))


def keys(value):
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys(v)}
    return {k for v in value for k in keys(v)} if isinstance(value, list) else set()


@pytest.mark.parametrize("term", TERMS)
def test_no_instructor_details(term):  # DEC-31
    text = (DATA / "catalog" / f"{term}.json").read_text()
    assert keys(json.loads(text)) == {
        "term", "source", "fetched_at", "courses", "skipped", "course", "reason",
        "course_id", "title", "description", "cross_listings", "credits_min", "credits_max",
        "prereq_text", "coreq_text", "enrollment_note", "forbidden_overlaps", "sections",
        "section_id", "component", "enroll_group", "meetings", "days", "start", "end",
        "start_date", "end_date",
    }  # fmt: skip
    for file in DATA.glob(f"*/{term}.json"):
        assert not re.findall(r"\b[a-z]{2,3}\d{1,5}\b|\S+@\S+", _words(file)), file


def _words(file):
    """The text a person wrote. Hashes and version labels look like NetIDs."""
    skip = {"input_hash", "prompt_version", "model", "created_at", "source"}

    def walk(value, key=""):
        if isinstance(value, dict):
            return " ".join(walk(v, k) for k, v in value.items())
        if isinstance(value, list):
            return " ".join(walk(v, key) for v in value)
        return value if isinstance(value, str) and key not in skip else ""

    return walk(json.loads(file.read_text()))


@pytest.mark.parametrize("term", TERMS)
def test_every_result_is_current(term):
    """Fails if a prompt or the catalog text changed without running ingestion again, or if a
    result was edited so that it no longer matches its text."""
    export, derived = cache.load_export(DATA, term), cache.load(DATA, term)
    tag_kind = cache.tag_kind(get_settings().topic_tags)
    assert set(derived.courses) == {c.course_id for c in export.courses}
    for course in export.courses:
        made: CourseDerivations = derived.courses[course.course_id]
        text = prereq_status.join(course.prereq_text, course.coreq_text)
        if prereq_status.classify(text) == "text":
            assert cache.is_current(made.prereq, cache.RULE_KIND, text)
            assert made.prereq.prompt_version == derive.RULE_VERSION
        assert cache.is_current(made.tags, tag_kind, cache.tag_text(course))
        assert made.tags.prompt_version == derive.TAG_VERSION
