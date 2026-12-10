"""extract_deadlines (T-6). CONTRACT: U4 implements `extract`."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.events import CandidateEvent
from app.tools import ownership


class ExtractDeadlinesInput(ToolInput):
    document_id: str = Field(min_length=1, max_length=100)


class ExtractDeadlinesOutput(BaseModel):
    events: list[CandidateEvent]


def extract(document_id: str, session_id: str) -> ExtractDeadlinesOutput:
    """Candidate deadlines from a document, all awaiting the student's review."""
    raise ToolFailure("unavailable", "Finding deadlines isn't available yet.")


def extract_deadlines(args: ExtractDeadlinesInput, ctx: AgentContext) -> ExtractDeadlinesOutput:
    ownership.require_document(ctx, args.document_id)
    return extract(args.document_id, ctx.session_id)
