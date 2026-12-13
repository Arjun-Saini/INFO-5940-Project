"""Prerequisite status, the structure parser, the trust gate and the anchor (US-17, US-18)."""

from __future__ import annotations

from datetime import date

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from app.ingest import anchor, prereq_status, rule_text
from app.ingest.rule_text import UnclearTextError, parse, standard_form
from app.ingest.trust_gate import check_rule
from app.models.courses import Section, find_course_ids
from app.models.derived import PrereqRule
from tests.strategies import altered, course_ids, rules, stated_rules


def c(course):
    return PrereqRule(op="course", course=course)


def e(course):
    return PrereqRule(op="course_or_equiv", course=course)


def both(*children):
    return PrereqRule(op="and", children=children)


def either(*children):
    return PrereqRule(op="or", children=children)


def checks(rule, text, score=0.97):
    return " | ".join(check_rule(rule, text, score, 0.8).failed_checks)


# --- Status


@pytest.mark.parametrize(
    "prereq, coreq, status",
    [
        ("", "", "none"),
        ("  ", None, "none"),
        ("None.", "", "none"),
        ("No prerequisites", None, "none"),
        ("None, but CS 2110 recommended", "", "text"),
        ("excellent programming skills", "", "text"),
        (None, None, "missing"),
        (None, "", "missing"),
        (None, "CS 2800", "text"),
        ("", "CS 2800", "text"),
        ("None", "CS 2800", "text"),
    ],
)
def test_status(prereq, coreq, status):  # DEC-19, DEC-29
    assert prereq_status.classify(prereq_status.join(prereq, coreq)) == status


@given(st.text(max_size=40), course_ids, st.text(max_size=40))
def test_text_with_a_course_code_is_never_none(before, course, after):
    text = f"{before} {course} {after}"
    assert find_course_ids(text)
    assert prereq_status.classify(text) == "text"


@given(st.none() | st.text(max_size=60), st.text(min_size=1, max_size=60), rules)
def test_corequisite_text_is_never_none_and_never_trusted(prereq, coreq, rule):
    assume(coreq.strip())
    text = prereq_status.join(prereq, coreq)
    assert prereq_status.classify(text) == "text"
    assert "'corequisite'" in checks(rule, text, 1.0)


# --- Structure


@pytest.mark.parametrize(
    "text, rule",
    [
        ("CS 2110 or equivalent, and MATH 1920", both(e("CS 2110"), c("MATH 1920"))),
        (
            "MATH 1110; CS 1110 or CS 1112; or equivalents.",
            both(e("MATH 1110"), either(e("CS 1110"), e("CS 1112"))),
        ),
        ("CS 2110 and CS 2800.", both(c("CS 2110"), c("CS 2800"))),
        ("CS 2110, CS 2800, and CS 3110", both(c("CS 2110"), c("CS 2800"), c("CS 3110"))),
        ("CS 1110 or CS 1112, and CS 2800", both(either(c("CS 1110"), c("CS 1112")), c("CS 2800"))),
        ("CS 1110, or CS 1112, or equivalent", either(e("CS 1110"), e("CS 1112"))),
        ("CS 4820.", c("CS 4820")),
    ],
)
def test_clear_text(text, rule):
    assert parse(text) == standard_form(rule)
    assert checks(rule, text) == ""


@pytest.mark.parametrize(
    "text",
    [
        "CS 3780 or CS 5780 and CS 2110 or equivalent.",  # real: CS 4787
        "CS 2110, and CS 2800 or MATH 2810",
        "CS 2110, CS 2800 or CS 3110",  # the comma may mean "and" (G2)
        "CS 2110, CS 2800, or CS 3110",
        "CS 2110 or CS 2112, CS 2800",
        "CS 2110, CS 2800",
        "CS 2110 and CS 2800 or equivalent",
        "CS 2110; MATH 1920 or equivalents",
        "CS 2110; MATH 1920, or equivalent",
        "CS 2110 or ENGRD 2110; CS 2800; or permission of instructor.",
        "MATH 2210 or MATH 2230-MATH 2240",
        "CS 2110/2112",
        "background equivalent to: CS 4820.",
        "(CS 2110 or CS 2112) and CS 2800",
        "not CS 2110",
        "CS 2110;",
        "CS 2110 CS 2800",
        "equivalent",
        "",
    ],
)
def test_unclear_text_is_refused(text):
    with pytest.raises(UnclearTextError):
        parse(text)


def test_a_very_long_list_is_refused_not_crashed():
    with pytest.raises(UnclearTextError):
        parse(" or ".join(f"CS {n}" for n in range(1000, 1060)))


@given(stated_rules())
def test_written_rules_are_read_back(pair):  # PBT-02
    rule, text = pair
    assert parse(text) == standard_form(rule)
    assert checks(rule, text) == ""


_words = [
    "CS 2110",
    "MATH 1920",
    "CS 2800",
    "and",
    "or",
    ",",
    ";",
    ".",
    "equivalent",
    "not",
    "(",
    ")",
]


@given(st.lists(st.sampled_from(_words), max_size=10).map(" ".join) | st.text(max_size=80))
def test_any_text_is_read_or_refused(text):
    try:
        rule = parse(text)
    except UnclearTextError:
        return
    assert set(rule.courses()) == set(find_course_ids(text))


@given(rules, st.randoms(use_true_random=False))
def test_standard_form(rule, random):
    once = standard_form(rule)
    assert standard_form(once) == once

    def shuffled(node):
        children = [shuffled(child) for child in node.children]
        random.shuffle(children)
        return node.model_copy(update={"children": children})

    assert standard_form(shuffled(rule)) == once


# --- Trust gate (NFR-TEST-05(d))


TEXT = "CS 2110 or equivalent, and MATH 1920"
RULE = both(e("CS 2110"), c("MATH 1920"))


@pytest.mark.parametrize(
    "rule, text, score, reason",
    [
        (e("CS 2110"), TEXT, 0.93, "MATH 1920 in source, not in rule"),
        (both(*RULE.children, c("CS 9999")), TEXT, 0.93, "CS 9999 in rule, not in source"),
        (c("CS 3410"), "CS 3410 or permission of instructor", 0.99, "'permission of instructor'"),
        (c("CS 2800"), "Corequisite: CS 2800", 0.99, "'corequisite'"),
        (both(c("CS 2110"), c("MATH 1920")), TEXT, 0.93, "no equivalent allowed in rule"),
        (RULE, TEXT, 0.71, "model score 0.71 is below 0.8"),
        (None, TEXT, None, "no valid rule was derived"),
        (
            either(c("CS 2110"), c("CS 2800")), "CS 2110 and CS 2800", 0.97,
            "and/or structure does not match the source",
        ),
        (
            both(either(c("CS 3780"), c("CS 5780")), c("CS 2110")),
            "CS 3780 or CS 5780 and CS 2110", 0.97, "and/or structure could not be verified",
        ),
        (c("CS 5780"), "CS 3780", 0.97, "CS 3780 in source, not in rule"),  # DEC-36
    ],
)  # fmt: skip
def test_each_check_names_its_reason(rule, text, score, reason):
    assert reason in checks(rule, text, score)


def test_the_example_from_the_stories_is_trusted():
    assert check_rule(RULE, TEXT, 0.93, 0.8).trusted
    assert check_rule(RULE, TEXT, 0.8, 0.8).trusted


@given(stated_rules(), st.data())
def test_a_rule_with_a_mistake_is_never_trusted(pair, data):
    rule, text = pair
    wrong = data.draw(altered(rule))
    assume(standard_form(wrong) != standard_form(rule))
    assert not check_rule(wrong, text, 1.0, 0.0).trusted


@given(stated_rules(), rules)
def test_a_rule_missing_a_course_is_never_trusted(pair, other):
    _, text = pair
    assume(set(find_course_ids(text)) - set(other.courses()))
    assert not check_rule(other, text, 1.0, 0.0).trusted


@given(st.none() | rules, st.text(max_size=100), st.floats(0, 1))
def test_the_gate_never_crashes(rule, text, score):
    check_rule(rule, text, score, 0.8)


# --- Anchor (DEC-06)


def section(component, start, number=1):
    return Section(
        section_id=f"CS 1110-{number:03}",
        course_id="CS 1110",
        component=component,
        start_date=start,
    )


def test_the_anchor_is_the_most_common_lecture_start():
    early, usual, late = date(2026, 8, 20), date(2026, 8, 24), date(2026, 10, 14)
    sections = [section("LEC", usual), section("LEC", usual), section("LEC", late)]
    sections += [section("DIS", early)] * 5 + [section("LEC", None)] * 5
    assert anchor.derive(sections, None) == usual
    assert anchor.derive(sections, late) == late
    assert anchor.derive([section("LEC", late), section("LEC", usual)], None) == usual
    assert anchor.derive([section("DIS", early)], None) is None


def test_phrases_are_lower_case():  # they are compared with lower-case text
    from app.ingest.trust_gate import UNEXPRESSIBLE_PHRASES

    assert all(p == p.lower() for p in UNEXPRESSIBLE_PHRASES)
    assert rule_text.parse("CS 2110") == c("CS 2110")
