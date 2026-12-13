"""The committed data files. data/derived/ is both ingestion's output and its cache."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from app.ingest.sources.base import CatalogCourse, CatalogExport
from app.models.courses import CourseId
from app.models.derived import DerivedRecordEnvelope, PrereqRule

DATA_DIR = Path("data")


class RuleDraft(BaseModel):
    """What the model answered, empty if it gave no valid rule. Whether the rule is trusted is
    never stored: the gate decides."""

    source_text: str = Field(max_length=3000)
    rule: PrereqRule | None = None
    score: float | None = Field(None, ge=0, le=1)


class DraftTag(BaseModel):
    tag: str = Field(max_length=30)
    score: float = Field(ge=0, le=1)
    justification: str = Field("", max_length=500)


class TagDraft(BaseModel):
    source_text: str = Field(max_length=6000)
    tags: list[DraftTag] = Field(max_length=30)


class CourseDerivations(BaseModel):
    prereq: DerivedRecordEnvelope[RuleDraft] | None = None
    tags: DerivedRecordEnvelope[TagDraft] | None = None


class DerivedFile(BaseModel):
    term: str = Field(max_length=10)
    courses: dict[CourseId, CourseDerivations] = Field(default_factory=dict)


class DataFileError(Exception):
    """Names the file and the place in it, never its content."""


RULE_KIND = "rule"


def tag_kind(vocabulary: tuple[str, ...]) -> str:
    """The vocabulary is part of what a saved result depends on."""
    return "tags:" + ",".join(vocabulary)


def tag_text(course: CatalogCourse) -> str:
    return f"{course.title}\n{course.description}"


def input_hash(kind: str, text: str, model: str, prompt_version: str) -> str:
    return hashlib.sha256(json.dumps([kind, text, model, prompt_version]).encode()).hexdigest()


def is_current[T: (RuleDraft, TagDraft)](
    envelope: DerivedRecordEnvelope[T], kind: str, text: str
) -> bool:
    """Whether the result was derived from this text. The file holds all that the hash needs."""
    expected = input_hash(kind, text, envelope.model, envelope.prompt_version)
    return envelope.input_hash == expected and envelope.payload.source_text == text


def load_export(data_dir: Path, term: str) -> CatalogExport | None:
    path = data_dir / "catalog" / f"{term}.json"
    export = _read(path, CatalogExport)
    if export and export.term != term:
        raise DataFileError(f"{path} holds another term.")
    return export


def save_export(data_dir: Path, export: CatalogExport) -> None:
    _write(data_dir / "catalog" / f"{export.term}.json", export)


def load(data_dir: Path, term: str) -> DerivedFile:
    path = data_dir / "derived" / f"{term}.json"
    derived = _read(path, DerivedFile) or DerivedFile(term=term)
    if derived.term != term:
        raise DataFileError(f"{path} holds another term.")
    return derived


def save(data_dir: Path, derived: DerivedFile) -> None:
    derived.courses = dict(sorted(derived.courses.items()))
    _write(data_dir / "derived" / f"{derived.term}.json", derived)


def _read[T: BaseModel](path: Path, kind: type[T]) -> T | None:
    if not path.exists():
        return None
    try:
        return kind.model_validate_json(path.read_bytes())
    except ValidationError as exc:
        where = ".".join(map(str, exc.errors()[0]["loc"])) or "the start"
        raise DataFileError(
            f"{path} is not valid, starting at {where}. Restore it from Git, or delete it and run "
            "ingestion again."
        ) from None


def _write(path: Path, model: BaseModel) -> None:
    """Written beside the file, then renamed, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(model.model_dump_json(indent=1) + "\n", encoding="utf-8")
    os.replace(partial, path)
