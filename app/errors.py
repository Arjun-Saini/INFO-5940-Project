"""Error types and the top-level handler (SECURITY-15)."""

from __future__ import annotations

import traceback
from collections.abc import Iterator
from contextlib import contextmanager

from app.models.agent import ToolFailure
from app.tracing import Trace, get_logger


class UserFacingError(Exception):
    """The message is safe to show to a student."""


class UploadRejected(UserFacingError):
    """The upload failed a check. `reason` is for the log, never for the student."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


class LLMUnavailableError(Exception):
    """Ollama did not answer. The message is safe to show to a student."""


class StructuredOutputError(Exception):
    """The model's JSON did not match the schema, twice."""


# Tool errors whose messages we wrote for people. The others can quote model output.
_SAFE_TOOL_ERRORS = {"missing_info", "no_match", "forbidden", "unknown_id", "unavailable"}


def student_message(failure: ToolFailure) -> str | None:
    """The tool error's message if it is fit to show, else None."""
    return failure.error.message if failure.error.kind in _SAFE_TOOL_ERRORS else None


@contextmanager
def top_level(trace: Trace) -> Iterator[None]:
    """Turn any error into a UserFacingError. Details go to the log, never to the student."""
    try:
        yield
    except Exception as exc:
        trace.error = type(exc).__name__
        if isinstance(exc, UserFacingError):
            raise
        # Frames only: an exception's message can hold student or document text.
        frames = "".join(traceback.format_tb(exc.__traceback__))
        get_logger("errors").error(
            "%s\n%s", type(exc).__name__, frames, extra={"trace_id": trace.trace_id}
        )
        message = None
        if isinstance(exc, LLMUnavailableError):
            message = str(exc)
        elif isinstance(exc, ToolFailure):
            message = student_message(exc)
        raise UserFacingError(
            message or f"Something went wrong. Please try again. (Reference: {trace.trace_id[:8]})"
        ) from exc
