"""A catalog in memory, standing in for app.db.courses_repo and derived_repo: the illustrative one
in tests/fixtures, or the real one in data/."""

from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache, partial
from pathlib import Path

import pytest

from app.config import get_settings
from app.db import courses_repo, derived_repo
from app.ingest import cache, seed
from app.models.courses import Course, find_course_ids
from app.models.derived import PrereqRecord, RecordStatus, TermInfo

DATA = Path(__file__).parents[2] / "data"
FIXTURE = Path(__file__).parents[1] / "fixtures" / "catalog" / "courses.json"


@lru_cache
def all_courses() -> dict[str, Course]:
    courses = json.loads(FIXTURE.read_text())["courses"]
    return {c["course_id"]: Course.model_validate(c) for c in courses}


@lru_cache
def all_prereqs() -> dict[str, PrereqRecord]:
    records = json.loads(FIXTURE.with_name("prereqs.json").read_text())["records"]
    return {r["course_id"]: PrereqRecord.model_validate(r) for r in records}


TERM = TermInfo(term="FA26", anchor=date(2026, 8, 26), anchor_source="derived")


@lru_cache
def fa26() -> tuple[dict[str, Course], dict[str, PrereqRecord]]:
    """The real catalog in data/, read the way the seed reads it."""
    settings = get_settings()
    export, derived = cache.load_export(DATA, "FA26"), cache.load(DATA, "FA26")
    courses, records = {}, {}
    for course in export.courses:
        made, threshold = derived.courses[course.course_id], settings.derive_confidence_threshold
        tags = seed.topic_tags(course, made, settings)
        fields = {
            name: getattr(course, name) for name in Course.model_fields if name != "topic_tags"
        }
        courses[course.course_id] = Course.model_validate({**fields, "topic_tags": tags})
        records[course.course_id] = seed.prereq_record(course, made, threshold)
    return courses, records


def section(section_id: str):
    course = all_courses()[section_id.rpartition("-")[0]]
    return next(s for s in course.sections if s.section_id == section_id)


def _with_tag(courses: dict[str, Course], tag: str) -> list[Course]:
    tagged = [c for c in courses.values() if any(t.tag == tag for t in c.topic_tags)]
    return sorted(tagged, key=lambda c: next(t.uncertain for t in c.topic_tags if t.tag == tag))


def _search(courses, query, *, level=None, credits=None, limit=50) -> list[Course]:
    ids, words = find_course_ids(query), set(re.findall(r"[a-z0-9]+", query.lower()))
    words -= courses_repo._NOISE
    scored = []
    for course in courses.values():
        if level and int(course.course_id.split()[1]) // 1000 != level // 1000:
            continue
        if credits and not course.credits_min <= credits <= course.credits_max:
            continue
        text = set(re.findall(r"[a-z0-9]+", f"{course.title} {course.description}".lower()))
        score = len(words & text)
        score += max(
            (10 if t.uncertain else 20 for t in course.topic_tags if t.tag in words), default=0
        )
        score += 100 * (course.course_id in ids)
        if score:
            scored.append((-score, course.course_id, course))
    return [course for *_, course in sorted(scored, key=lambda s: s[:2])][:limit]


def install(patch: pytest.MonkeyPatch, *, real: bool = False) -> None:
    courses, records = fa26() if real else (all_courses(), all_prereqs())

    def get_prereqs(course_ids) -> dict[str, PrereqRecord]:
        missing = RecordStatus.MISSING
        return {c: records.get(c) or PrereqRecord(course_id=c, status=missing) for c in course_ids}

    patch.setattr(courses_repo, "get_course", courses.get)
    patch.setattr(courses_repo, "all_courses", lambda: list(courses.values()))
    patch.setattr(derived_repo, "get_prereqs", get_prereqs)
    patch.setattr(derived_repo, "get_term", lambda: TERM)
    patch.setattr(courses_repo, "courses_with_tag", partial(_with_tag, courses))
    patch.setattr(courses_repo, "search", partial(_search, courses))
