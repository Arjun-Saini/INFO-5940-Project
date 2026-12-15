"""Upload checks (UP-1). Security-critical: this is the only way to make a ValidatedPdf.

The checks run in a fixed order, and the cheap ones run before the parser sees a byte (BR-01).
"""

from __future__ import annotations

from typing import Final

import pymupdf

from app.errors import UploadRejected
from app.models.materials import ValidatedPdf

MAX_BYTES: Final = 20 * 1024 * 1024
MAX_PAGES: Final = 100
MAX_FILENAME_CHARS: Final = 200
_SIGNATURE: Final = b"%PDF-"

NOT_A_PDF: Final = "This file isn't a PDF."
TOO_LARGE: Final = "This file is over 20 MB."
TOO_LONG: Final = f"This PDF is too long. The limit is {MAX_PAGES} pages."
UNREADABLE: Final = "Couldn't read this PDF."

# MuPDF writes what it finds in a broken file to stderr. Our log says what students need to know.
pymupdf.TOOLS.mupdf_display_errors(False)  # type: ignore[no-untyped-call]
pymupdf.TOOLS.mupdf_display_warnings(False)  # type: ignore[no-untyped-call]


def _clean_name(filename: str) -> str:
    """The base name, without control characters."""
    name = filename.replace("\\", "/").rpartition("/")[2]
    return "".join(c for c in name if c.isprintable()).strip()


def validate(filename: str, data: bytes) -> ValidatedPdf:
    name = _clean_name(filename)
    if not name.lower().endswith(".pdf"):
        raise UploadRejected(NOT_A_PDF, "file extension")
    if len(name) > MAX_FILENAME_CHARS:
        raise UploadRejected("This file's name is too long.", "filename length")
    if len(data) > MAX_BYTES:
        raise UploadRejected(TOO_LARGE, "size")
    if _SIGNATURE not in data[:1024]:
        raise UploadRejected(NOT_A_PDF, "signature")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
            encrypted = doc.needs_pass or bool((doc.metadata or {}).get("encryption"))
            pages = doc.page_count
    except Exception as exc:  # PyMuPDF raises several unrelated types
        raise UploadRejected(UNREADABLE, f"parser: {type(exc).__name__}") from exc
    if encrypted:
        raise UploadRejected(UNREADABLE, "encrypted")
    if pages < 1:
        raise UploadRejected(UNREADABLE, "no pages")
    if pages > MAX_PAGES:
        raise UploadRejected(TOO_LONG, "page count")
    return ValidatedPdf(filename=name, data=data, page_count=pages)
