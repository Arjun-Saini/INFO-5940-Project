"""Reads of what ingestion derived, for the configured term. Ingestion (U1) owns the write side."""

from __future__ import annotations

from collections.abc import Iterable

from app.config import get_settings
from app.db.connection import get_conn
from app.models.derived import PrereqRecord, RecordStatus, TermInfo


def get_prereqs(course_ids: Iterable[str]) -> dict[str, PrereqRecord]:
    """A record for every course asked for. One with nothing stored counts as missing, so it
    can never look like a course without prerequisites (NFR-COR-02)."""
    wanted = list(dict.fromkeys(course_ids))
    records = {c: PrereqRecord(course_id=c, status=RecordStatus.MISSING) for c in wanted}
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT course_id, status, rule, source_text, model_score, failed_checks "
            "FROM prereq_records WHERE term = %s AND course_id = ANY(%s)",
            (get_settings().course_term, wanted),
        )
        records |= {row["course_id"]: PrereqRecord.model_validate(row) for row in rows}
    return records


def get_prereq(course_id: str) -> PrereqRecord:
    return get_prereqs([course_id])[course_id]


def get_term() -> TermInfo | None:
    """None until the catalog has been loaded."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT term, anchor, anchor_source FROM terms WHERE term = %s",
            (get_settings().course_term,),
        ).fetchone()
    return TermInfo.model_validate(row) if row else None
