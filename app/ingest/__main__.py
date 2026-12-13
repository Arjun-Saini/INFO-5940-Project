"""uv run python -m app.ingest [--term FA26] [--subjects CS]

Turns a term's public catalog into two files in data/, which the app loads when it starts. Commit
both files. Never edit them by hand: change the prompt or the parser and run this again.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from app.config import Settings, get_settings
from app.errors import LLMUnavailableError, StructuredOutputError
from app.ingest import anchor, cache, derive, prereq_status, seed
from app.ingest.cache import CourseDerivations, DataFileError
from app.ingest.sources.base import CatalogCourse, CatalogExport, CourseSource, SourceError
from app.ingest.sources.class_roster import ClassRosterSource
from app.models.derived import RecordStatus
from app.tracing import Trace, get_logger

log = get_logger("ingest")


def main(argv: list[str], source: CourseSource | None = None, data_dir: Path | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ingest", description=__doc__)
    parser.add_argument("--term", help="for example FA26. Default: COURSE_TERM")
    parser.add_argument("--subjects", help="for example CS,MATH. Default: SUBJECTS")
    options = parser.parse_args(argv)
    given = {"course_term": options.term, "subjects": options.subjects}
    try:
        base = get_settings()
        # Checked by the same rules as .env, because both values go into a web request.
        settings = Settings.model_validate(
            base.model_dump() | {k: v for k, v in given.items() if v is not None}
        )
    except ValidationError as exc:
        for error in exc.errors():
            log.error("setting %s: %s", ".".join(map(str, error["loc"])) or "-", error["msg"])
        return 1
    try:
        return run(settings, source or ClassRosterSource(), data_dir or cache.DATA_DIR)
    except (SourceError, DataFileError) as exc:
        log.error("%s Nothing was changed.", exc)
    except LLMUnavailableError as exc:
        log.error("%s Finished results are saved. Run this again to continue.", exc)
    return 1


def run(settings: Settings, source: CourseSource, data_dir: Path) -> int:
    term = settings.course_term
    derived = cache.load(data_dir, term)  # first, so that an invalid file stops the run early
    previous = cache.load_export(data_dir, term)
    export = source.fetch(term, list(settings.subjects))
    if previous and previous.model_copy(update={"fetched_at": export.fetched_at}) == export:
        export = previous  # unchanged, so keep the file as it is
    else:
        cache.save_export(data_dir, export)
    log.info("saved %d courses for %s", len(export.courses), term)

    current = {c.course_id for c in export.courses}
    if set(derived.courses) - current:
        derived.courses = {k: v for k, v in derived.courses.items() if k in current}
        cache.save(data_dir, derived)
    trace = Trace(session_id="ingest", action="ingest")
    failures: list[str] = []
    for number, course in enumerate(export.courses, 1):
        made = derived.courses.setdefault(course.course_id, CourseDerivations())
        called = _derive_rule(course, made, settings, trace)
        if called:
            cache.save(data_dir, derived)
        if _derive_tags(course, made, settings, trace, failures):
            called = True
            cache.save(data_dir, derived)
        state = "derived" if called else "unchanged"
        log.info("%d/%d %s %s", number, len(export.courses), course.course_id, state)
    _report(export, derived, settings, failures)
    return 0


def _derive_rule(
    course: CatalogCourse, made: CourseDerivations, settings: Settings, trace: Trace
) -> bool:
    """Whether a new result was saved in `made`."""
    text = prereq_status.join(course.prereq_text, course.coreq_text)
    if text is None or prereq_status.classify(text) != "text":
        changed, made.prereq = made.prereq is not None, None
        return changed
    wanted = cache.input_hash(cache.RULE_KIND, text, settings.agent_model, derive.RULE_VERSION)
    if made.prereq and made.prereq.input_hash == wanted:
        return False
    made.prereq = derive.prereq_rule(text, settings.agent_model, trace)
    return True


def _derive_tags(
    course: CatalogCourse,
    made: CourseDerivations,
    settings: Settings,
    trace: Trace,
    failures: list[str],
) -> bool:
    text, vocabulary = cache.tag_text(course), settings.topic_tags
    kind = cache.tag_kind(vocabulary)
    wanted = cache.input_hash(kind, text, settings.agent_model, derive.TAG_VERSION)
    if made.tags and made.tags.input_hash == wanted:
        return False
    try:
        made.tags = derive.topic_tags(text, vocabulary, settings.agent_model, trace)
    except StructuredOutputError:
        failures.append(course.course_id)
        return False
    return True


def _report(
    export: CatalogExport, derived: cache.DerivedFile, settings: Settings, failures: list[str]
) -> None:
    """The same judgment the seed makes. It is shown here and never saved."""
    threshold = settings.derive_confidence_threshold
    records = [
        seed.prereq_record(c, derived.courses[c.course_id], threshold) for c in export.courses
    ]
    tags = [
        t
        for c in export.courses
        for t in seed.topic_tags(c, derived.courses[c.course_id], settings)
    ]
    for skipped in export.skipped:
        log.warning("skipped %s: %s", skipped.course, skipped.reason)
    for record in records:
        if record.status is RecordStatus.UNCERTAIN:
            log.info("uncertain %s: %s", record.course_id, "; ".join(record.failed_checks))
    for failure in failures:
        log.warning("no valid topic tags from the model, will be tried again next run: %s", failure)
    counts = Counter(r.status.value for r in records)
    first_day = anchor.derive((s for c in export.courses for s in c.sections), settings.term_start)
    log.info(
        "%d courses, %d skipped. Prerequisites: %d none, %d trusted, %d uncertain, %d missing. "
        "Topic tags: %d, of which %d uncertain. Tag failures: %d. Week 1 is counted from %s.",
        len(records), len(export.skipped), counts["none"], counts["trusted"],
        counts["uncertain"], counts["missing"], len(tags), sum(t.uncertain for t in tags),
        len(failures), first_day,
    )  # fmt: skip


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
