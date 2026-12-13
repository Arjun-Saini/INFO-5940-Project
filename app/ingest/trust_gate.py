"""Decides whether a rule the model derived can be trusted (FR-ING-07). Pure functions.

The seed runs this on every load, so an edited data file cannot mark a rule as trusted.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from app.ingest import rule_text
from app.models.courses import find_course_ids
from app.models.derived import PrereqRule

# Conditions a rule cannot hold. Extend this list freely: the structure check already refuses
# unknown words, and these give the student a clearer reason.
UNEXPRESSIBLE_PHRASES = (
    "permission of instructor", "permission of the instructor", "consent of instructor",
    "consent of the instructor", "corequisite", "co-requisite", "concurrent enrollment",
    "concurrently", "recommended", "background equivalent to", "minimum grade", "grade of",
    "level or above", "majors", "experience", "familiarity", "coursework", "foundation in",
)  # fmt: skip


class GateResult(BaseModel):
    failed_checks: list[str]

    @property
    def trusted(self) -> bool:
        return not self.failed_checks


def check_rule(
    rule: PrereqRule | None, source_text: str, score: float | None, threshold: float
) -> GateResult:
    """Runs every check, so the student sees every reason."""
    failed: list[str] = []
    text = " ".join(source_text.lower().split())
    if rule is None or score is None:
        failed.append("no valid rule was derived")  # (e)
    else:
        in_text, in_rule = set(find_course_ids(source_text)), set(rule.courses())
        if lost := sorted(in_text - in_rule):  # (a)
            failed.append(f"{', '.join(lost)} in source, not in rule")
        if invented := sorted(in_rule - in_text):  # (b)
            failed.append(f"{', '.join(invented)} in rule, not in source")
        if score < threshold:  # (d)
            failed.append(f"model score {score:.2f} is below {threshold:g}")
    if found := [p for p in UNEXPRESSIBLE_PHRASES if p in text]:  # (c)
        failed.append("wording not expressible: " + ", ".join(f"'{p}'" for p in found))
    elif re.search(r"\bequivalent", text) and rule and not _has_equivalent(rule):
        failed.append("'equivalent' in source, but no equivalent allowed in rule")
    try:  # (f)
        expected = rule_text.parse(source_text)
    except rule_text.UnclearTextError as exc:
        failed.append(f"and/or structure could not be verified: {exc}")
    else:
        if rule and rule_text.standard_form(rule) != expected:
            failed.append("and/or structure does not match the source")
    return GateResult(failed_checks=failed)


def _has_equivalent(rule: PrereqRule) -> bool:
    return rule.op == "course_or_equiv" or any(map(_has_equivalent, rule.children))
