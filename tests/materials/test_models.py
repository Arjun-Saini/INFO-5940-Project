"""The models U4 adds (NFR-TEST-05(f))."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.models.events import EventEdit
from tests import strategies as own


@given(st.one_of(own.documents, own.events(), own.review_rows, own.event_edits, own.audits))
def test_every_model_survives_json(value):  # PBT-02
    back = type(value).model_validate_json(value.model_dump_json())
    assert back == value


@given(own.events())
def test_an_all_day_date_stays_a_date(event):
    back = type(event).model_validate_json(event.model_dump_json())
    assert isinstance(back.interpreted, datetime) == isinstance(event.interpreted, datetime)


@pytest.mark.parametrize(
    "fields",
    [
        {"action": "edit"},  # an edit needs a date
        {"action": "confirm", "interpreted": date(2026, 10, 2)},
        {"action": "edit", "interpreted": datetime(2026, 10, 2, 23, 59)},  # which time zone?
        {"action": "delete"},
    ],
)
def test_an_edit_that_makes_no_sense_is_refused(fields):
    with pytest.raises(ValidationError):
        EventEdit(**fields)
