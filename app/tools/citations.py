"""Citation validation (CV-1). CONTRACT: U4 implements `validate`."""

from __future__ import annotations

from app.models.agent import ToolFailure
from app.models.materials import CitationCheck, DraftAnswer, Passage


def validate(answer: DraftAnswer, evidence: list[Passage]) -> CitationCheck:
    """Check cited labels, quoted dates and numbers against the evidence (FR-MAT-07).

    Until this exists, the materials agent shows every answer as unverified.
    """
    raise ToolFailure("unavailable", "Verifying answers isn't available yet.")
