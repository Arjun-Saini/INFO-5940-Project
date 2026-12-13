"""Loads the committed data files into Postgres at every start (FR-ING-13).

The files are not trusted: both are validated, and the whole trust gate runs on every rule.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from pydantic import BaseModel

from app.config import Settings, get_settings
from app.db import courses_repo, derived_repo
from app.db.connection import get_conn
from app.ingest import anchor, cache, prereq_status, trust_gate
from app.ingest.cache import CourseDerivations, RuleDraft
from app.ingest.sources.base import CatalogCourse
from app.models.courses import Course, TopicTag
from app.models.derived import PrereqRecord, RecordStatus, TermInfo


class SeedReport(BaseModel):
    term: str
    courses: int
    sections: int
    prereqs: dict[str, int]
    tags: int
    uncertain_tags: int
    anchor: str | None

    def __str__(self) -> str:
        status = ", ".join(f"{count} {name}" for name, count in sorted(self.prereqs.items()))
        return (
            f"{self.courses} courses and {self.sections} sections for {self.term}; "
            f"prerequisites: {status}; {self.tags} topic tags, {self.uncertain_tags} uncertain; "
            f"Week 1 is counted from {self.anchor or 'no date (none found)'}"
        )


def prereq_record(
    course: CatalogCourse, derived: CourseDerivations, threshold: float
) -> PrereqRecord:
    text = prereq_status.join(course.prereq_text, course.coreq_text)
    status = prereq_status.classify(text)
    if status == "missing":
        return PrereqRecord(course_id=course.course_id, status=RecordStatus.MISSING)
    if status == "none":
        return PrereqRecord(
            course_id=course.course_id, status=RecordStatus.NONE, source_text=text or ""
        )
    assert text is not None
    made = derived.prereq
    current = made is not None and cache.is_current(made, cache.RULE_KIND, text)
    draft = made.payload if made and current else RuleDraft(source_text=text)
    result = trust_gate.check_rule(draft.rule, text, draft.score, threshold)
    return PrereqRecord(
        course_id=course.course_id,
        status=RecordStatus.TRUSTED if result.trusted else RecordStatus.UNCERTAIN,
        rule=draft.rule,
        source_text=text,
        model_score=draft.score,
        failed_checks=result.failed_checks,
    )


def topic_tags(
    course: CatalogCourse, derived: CourseDerivations, settings: Settings
) -> list[TopicTag]:
    made = derived.tags
    kind = cache.tag_kind(settings.topic_tags)
    if made is None or not cache.is_current(made, kind, cache.tag_text(course)):
        return []
    tags = {t.tag: t for t in sorted(made.payload.tags, key=lambda t: t.score)}  # highest wins
    return [
        TopicTag(
            tag=t.tag,
            confidence=t.score,
            justification=t.justification,
            uncertain=t.score < settings.derive_confidence_threshold,
        )
        for t in tags.values()
        if t.tag in settings.topic_tags
    ]


def load(data_dir: Path) -> SeedReport | None:
    """Replace the term's rows in one transaction. None if there is no export for the term.
    Raises DataFileError if a file is invalid."""
    settings = get_settings()
    term = settings.course_term
    export = cache.load_export(data_dir, term)
    if export is None:
        return None
    derived = cache.load(data_dir, term)
    courses: list[Course] = []
    records = []
    for item in export.courses:
        made = derived.courses.get(item.course_id, CourseDerivations())
        record = prereq_record(item, made, settings.derive_confidence_threshold)
        # The result behind the record, unless it was out of date and not used.
        records.append((record, made.prereq if record.rule else None))
        courses.append(
            Course(
                **item.model_dump(exclude={"prereq_text", "coreq_text"}),
                prereq_text=prereq_status.join(item.prereq_text, item.coreq_text),
                topic_tags=topic_tags(item, made, settings),
            )
        )
    sections = [s for c in courses for s in c.sections]
    first_day = anchor.derive(sections, settings.term_start)
    info = None
    if first_day:
        source = "override" if settings.term_start else "derived"
        info = TermInfo(term=term, anchor=first_day, anchor_source=source)
    with get_conn() as conn:
        courses_repo.replace_term(conn, term, courses)
        derived_repo.save_prereqs(conn, term, records)
        derived_repo.replace_term_info(conn, term, info)
    tags = [t for c in courses for t in c.topic_tags]
    return SeedReport(
        term=term,
        courses=len(courses),
        sections=len(sections),
        prereqs=Counter(record.status.value for record, _ in records),
        tags=len(tags),
        uncertain_tags=sum(t.uncertain for t in tags),
        anchor=str(first_day) if first_day else None,
    )
