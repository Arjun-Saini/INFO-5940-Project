"""Reads the and/or structure of prerequisite text without the model (DEC-26).

It accepts only course codes, "and", "or", commas, semicolons and "or equivalent". Anything else,
and anything that can be read two ways, is refused, which makes the rule uncertain.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import ValidationError

from app.models.derived import PrereqRule

_CODE = r"[A-Z]{2,6} \d{4}"
# "A or B or C", or with a comma before each "or".
_OR_LIST = re.compile(rf"{_CODE}(?:,? or {_CODE})*")
# The same with "and", and also "A, B and C". Bare commas are not allowed in an "or" list: in
# "A, B or C" the comma may mean "and".
_AND_LIST = re.compile(rf"{_CODE}(?:,? and {_CODE})*|{_CODE}(?:, {_CODE})+,? and {_CODE}")


class UnclearTextError(Exception):
    """Why the text has no single reading."""


def parse(text: str) -> PrereqRule:
    """The rule the text states, in standard form. Raises UnclearTextError."""
    body = " ".join(text.split()).removesuffix(".").strip()
    all_equivalent = False
    if match := re.search(r"; or equivalents?$", body):
        body, all_equivalent = body[: match.start()], True
    segments = [s.strip() for s in body.split(";")]
    parts = [part for segment in segments for part in _split_and(segment)]
    try:
        rules = [_part(p, len(parts) == 1, all_equivalent) for p in parts]
        return standard_form(_group("and", rules))
    except ValidationError as exc:
        raise UnclearTextError("the text is too long to check") from exc


def _split_and(segment: str) -> list[str]:
    """Split at ", and", unless what follows has an "or" that could belong to either side."""
    if _AND_LIST.fullmatch(segment):
        return [segment]
    tail: list[str] = []
    while ", and " in segment:
        left, _, right = segment.rpartition(", and ")
        if re.search(r"\bor\b", right):
            break
        segment = left
        tail.insert(0, right)
    return [segment, *tail]


def _part(part: str, is_only_part: bool, all_equivalent: bool) -> PrereqRule:
    equivalent = all_equivalent
    if match := re.search(r"(,?) or equivalent(s?)$", part):
        if (match[1] or match[2]) and not is_only_part:
            raise UnclearTextError('it is unclear which courses "or equivalent" covers')
        part, equivalent = part[: match.start()], True
        if " and " in part:
            mixed = " or " in part
            raise UnclearTextError(
                _why(part) if mixed else 'it is unclear which courses "or equivalent" covers'
            )
    joiner: Literal["and", "or"]
    if _OR_LIST.fullmatch(part):
        joiner = "or"
    elif _AND_LIST.fullmatch(part):
        joiner = "and"
    else:
        raise UnclearTextError(_why(part))
    op: Literal["course", "course_or_equiv"] = "course_or_equiv" if equivalent else "course"
    return _group(joiner, [PrereqRule(op=op, course=c) for c in re.findall(_CODE, part)])


def _why(part: str) -> str:
    words = set(re.findall(r"[^\s,]+", re.sub(_CODE, " ", part)))
    if words == {"and", "or"}:
        return 'the text mixes "and" and "or" without a clear grouping'
    if words <= {"and", "or"}:
        return "the text's punctuation leaves its and/or structure unclear"
    return "the text has words a rule cannot hold"


def _group(op: Literal["and", "or"], rules: list[PrereqRule]) -> PrereqRule:
    return rules[0] if len(rules) == 1 else PrereqRule(op=op, children=rules)


def standard_form(rule: PrereqRule) -> PrereqRule:
    """One form for rules that mean the same: nested groups of one kind are flattened, repeats
    removed and children sorted."""
    if rule.op not in ("and", "or"):
        return rule
    children: dict[str, PrereqRule] = {}
    for child in map(standard_form, rule.children):
        for item in child.children if child.op == rule.op else [child]:
            children[item.model_dump_json()] = item
    return _group("and" if rule.op == "and" else "or", [children[key] for key in sorted(children)])
