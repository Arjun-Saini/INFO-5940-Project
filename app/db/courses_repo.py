"""The course catalog. Reads are for the configured term.

Search uses course codes, topic tags and full text, not
embeddings (U0 design decision 8).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from psycopg.types.json import Jsonb

from app.config import get_settings
from app.db.connection import Connection, get_conn
from app.models.courses import Course, find_course_ids

_SELECT = """
SELECT c.course_id, c.title, c.description, c.cross_listings, c.credits_min, c.credits_max,
       c.prereq_text, c.enrollment_note, c.forbidden_overlaps,
       COALESCE((SELECT jsonb_agg(jsonb_build_object(
                            'section_id', s.section_id, 'course_id', s.course_id,
                            'component', s.component, 'enroll_group', s.enroll_group,
                            'meetings', s.meetings,
                            'start_date', s.start_date, 'end_date', s.end_date)
                        ORDER BY s.section_id)
                 FROM sections s
                 WHERE s.term = c.term AND s.course_id = c.course_id), '[]') AS sections,
       COALESCE((SELECT jsonb_agg(jsonb_build_object(
                            'tag', t.tag, 'confidence', t.confidence,
                            'justification', t.justification, 'uncertain', t.uncertain)
                        ORDER BY t.tag)
                 FROM topic_tags t
                 WHERE t.term = c.term AND t.course_id = c.course_id), '[]') AS topic_tags
FROM courses c
"""

_BY_ID = _SELECT + "WHERE c.term = %(term)s AND c.course_id = %(course_id)s"

_ALL = _SELECT + "WHERE c.term = %(term)s ORDER BY c.course_id"

_BY_TAG = (
    _SELECT
    + """
JOIN topic_tags tag ON tag.term = c.term AND tag.course_id = c.course_id
WHERE c.term = %(term)s AND tag.tag = %(tag)s
ORDER BY tag.uncertain, tag.confidence DESC, c.course_id
"""
)

# A course code beats a trusted topic tag, then an uncertain one, then a text match.
_SEARCH = (
    _SELECT
    + """
CROSS JOIN LATERAL (
    SELECT c.course_id = ANY(%(ids)s) AS by_id,
           (SELECT max(CASE WHEN t.uncertain THEN 1 ELSE 2 END) FROM topic_tags t
            WHERE t.term = c.term AND t.course_id = c.course_id
              AND t.tag = ANY(%(words)s)) AS by_tag,
           c.search @@ to_tsquery('english', %(tsquery)s) AS by_text,
           ts_rank(c.search, to_tsquery('english', %(tsquery)s)) AS rank
) m
WHERE c.term = %(term)s
  AND (m.by_id OR m.by_tag IS NOT NULL OR m.by_text)
  AND (%(level)s::int IS NULL OR split_part(c.course_id, ' ', 2)::int / 1000 = %(level)s / 1000)
  AND (%(credits)s::real IS NULL OR %(credits)s BETWEEN c.credits_min AND c.credits_max)
ORDER BY m.by_id DESC, m.by_tag DESC NULLS LAST, m.rank DESC, c.course_id
LIMIT %(limit)s
"""
)

# Words students use for any course, which would match half the catalog.
_NOISE = {"class", "classes", "course", "courses", "elective", "electives"}


def _fetch(query: str, params: dict[str, Any]) -> list[Course]:
    with get_conn() as conn:
        rows = conn.execute(query, {**params, "term": get_settings().course_term})
        return [Course.model_validate(row) for row in rows]


def get_course(course_id: str) -> Course | None:
    return next(iter(_fetch(_BY_ID, {"course_id": course_id})), None)


def all_courses() -> list[Course]:
    return _fetch(_ALL, {})


def courses_with_tag(tag: str) -> list[Course]:
    """Trusted tags first, then uncertain ones."""
    return _fetch(_BY_TAG, {"tag": tag})


def search(
    query: str, *, level: int | None = None, credits: float | None = None, limit: int = 50
) -> list[Course]:
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _NOISE]
    return _fetch(
        _SEARCH,
        {
            "ids": find_course_ids(query),
            "words": words,
            "tsquery": " | ".join(words),
            "level": level,
            "credits": credits,
            "limit": limit,
        },
    )


def replace_term(conn: Connection, term: str, courses: Iterable[Course]) -> None:
    """Delete the term's catalog and insert this one. The caller owns the transaction.

    Deleting a course also deletes its sections, tags and prerequisite record.
    """
    courses = list(courses)
    conn.execute("DELETE FROM courses WHERE term = %s", (term,))
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO courses (term, course_id, title, description, cross_listings, "
            "credits_min, credits_max, prereq_text, enrollment_note, forbidden_overlaps) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    term, c.course_id, c.title, c.description, c.cross_listings, c.credits_min,
                    c.credits_max, c.prereq_text, c.enrollment_note, c.forbidden_overlaps,
                )
                for c in courses
            ],
        )  # fmt: skip
        cursor.executemany(
            "INSERT INTO sections (term, section_id, course_id, component, enroll_group, "
            "meetings, start_date, end_date) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    term, s.section_id, s.course_id, s.component, s.enroll_group,
                    Jsonb([m.model_dump(mode="json") for m in s.meetings]), s.start_date,
                    s.end_date,
                )
                for c in courses
                for s in c.sections
            ],
        )  # fmt: skip
        cursor.executemany(
            "INSERT INTO topic_tags (term, course_id, tag, confidence, justification, uncertain) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [
                (term, c.course_id, t.tag, t.confidence, t.justification, t.uncertain)
                for c in courses
                for t in c.topic_tags
            ],
        )
