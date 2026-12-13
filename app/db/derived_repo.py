"""What ingestion derived. Reads are for the configured term."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from psycopg.types.json import Jsonb

from app.config import get_settings
from app.db.connection import Connection, get_conn
from app.models.derived import DerivedRecordEnvelope, PrereqRecord, RecordStatus, TermInfo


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


def save_prereqs(
    conn: Connection,
    term: str,
    records: Iterable[tuple[PrereqRecord, DerivedRecordEnvelope[Any] | None]],
) -> None:
    """Insert one record per course, each with the model result behind it, if there is one."""
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO prereq_records (term, course_id, status, rule, source_text, model_score, "
            "failed_checks, input_hash, model, prompt_version, derived_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    term, r.course_id, r.status,
                    Jsonb(r.rule.model_dump(mode="json")) if r.rule else None,
                    r.source_text, r.model_score, r.failed_checks,
                    made.input_hash if made else None,
                    made.model if made else None,
                    made.prompt_version if made else None,
                    made.created_at if made else None,
                )
                for r, made in records
            ],
        )  # fmt: skip


def replace_term_info(conn: Connection, term: str, info: TermInfo | None) -> None:
    conn.execute("DELETE FROM terms WHERE term = %s", (term,))
    if info:
        conn.execute(
            "INSERT INTO terms (term, anchor, anchor_source) VALUES (%s, %s, %s)",
            (info.term, info.anchor, info.anchor_source),
        )
