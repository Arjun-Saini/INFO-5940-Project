"""search_materials (T-5) and document ownership: BR-13 to 16, BR-38, MS-02."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.models.agent import ToolFailure
from app.tools import materials, ownership
from app.tools.materials import SearchMaterialsInput, fuse, search_materials
from tests.fakes import materials as fake
from tests.fakes import session

CONTEXT = session.kept().context()


def search(*queries, **filters):
    return search_materials(SearchMaterialsInput(queries=list(queries), **filters), CONTEXT)


def refused(kind, **filters):
    with pytest.raises(ToolFailure) as caught:
        search("late policy", **filters)
    assert caught.value.error.kind == kind


def test_the_best_passages_come_first(store):
    store.add(*[f"Filler number {i}" for i in range(8)], "Late work: two slip days")
    output = search("slip days")
    assert len(output.passages) == 5
    assert output.passages[0].chunk.text == "Late work: two slip days"
    assert [p.label for p in output.passages] == ["C1", "C2", "C3", "C4", "C5"]


def test_a_question_need_not_match_every_word(store):  # G4
    store.add("HW3: due Friday of Week 6", "Nothing here")
    passages = materials.retrieve(
        ["When is CS 3780 HW3 due?"], [fake.COURSE], [], session.SESSION
    ).passages
    assert passages[0].chunk.text.startswith("HW3")


def test_only_this_session_and_its_courses_are_searched(store):  # MS-02
    store.add("Late policy of another student", session="other-session")
    store.add("Late policy", meta=fake.document("doc-2", "CS 2110"))  # not in the schedule
    refused("no_match")
    refused("forbidden", course_ids=["CS 2110"])
    refused("forbidden", document_ids=["doc-1"])  # exists, in the other session
    refused("forbidden", document_ids=["doc-2"])
    refused("forbidden", document_ids=["doc-9"])


def test_filters(store):
    store.add("Late policy one")
    store.add("Late policy two", meta=fake.document("doc-2"))
    store.add("Late policy three", meta=fake.document("doc-3", "CS 4820"))
    assert len(search("late").passages) == 3
    assert len(search("late", course_ids=[fake.COURSE]).passages) == 2
    (only,) = search("late", document_ids=["doc-2"]).passages
    assert only.chunk.document_id == "doc-2"


def test_the_owner_gets_the_document(store):
    meta = store.add("x")
    assert ownership.require_document(CONTEXT, meta.document_id) == meta


@pytest.mark.parametrize(
    "query, expected",
    [
        ('late "policy" -homework', "late OR policy OR homework"),  # no operators get through
        ("this OR that", "this OR that"),
        ("???", ""),
    ],
)
def test_search_operators_are_not_passed_on(query, expected):
    assert materials._any_word(query) == expected


rankings = st.lists(st.lists(st.sampled_from("abcdefghij"), unique=True, max_size=10), max_size=6)


@given(rankings)
def test_fusion(drawn):  # PBT-03
    result = fuse(drawn)
    everything = {c for ranking in drawn for c in ranking}
    assert len(result) == len(set(result)) == min(5, len(everything))
    assert set(result) <= everything
    if drawn and all(r and r[0] == drawn[0][0] for r in drawn):
        assert result[0] == drawn[0][0]
