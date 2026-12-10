"""export_ics (T-7). CONTRACT: U4 implements `build`."""

from __future__ import annotations

from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.events import IcsFile, NothingToExport


class ExportIcsInput(ToolInput):
    """No arguments: which events to export comes from the session (AD-12)."""


def build(session_id: str, course_ids: list[str]) -> IcsFile | NothingToExport:
    """An .ics file of the session's confirmed events for these courses."""
    raise ToolFailure("unavailable", "Exporting a calendar isn't available yet.")


def export_ics(args: ExportIcsInput, ctx: AgentContext) -> IcsFile | NothingToExport:
    return build(ctx.session_id, ctx.active_course_ids)
