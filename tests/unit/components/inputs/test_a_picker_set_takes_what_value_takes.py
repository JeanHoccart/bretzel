"""``.set()`` takes what ``value=`` takes: a ``date``, a ``time``, an ``Enum``."""

from __future__ import annotations

import datetime as dt
import enum

import pytest

from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.testing import render_isolated
from bretzel.components.inputs._picker import normalise_option
from bretzel.components.inputs.combobox.combobox import Combobox
from bretzel.components.inputs.date_picker.date_picker import DatePicker
from bretzel.components.inputs.date_range_picker.date_range_picker import DateRangePicker
from bretzel.components.inputs.month_picker.month_picker import MonthPicker
from bretzel.components.inputs.radio.radio import RadioGroup
from bretzel.components.inputs.select.select import Select
from bretzel.components.inputs.time_picker.time_picker import TimePicker
from bretzel.components.inputs.week_picker.week_picker import WeekPicker

_DAY = dt.date(2026, 11, 9)


@pytest.mark.parametrize(
    ("cls", "value", "expected"),
    [
        (DatePicker, _DAY, '"2026-11-09"'),
        (WeekPicker, _DAY, '"2026-11-09"'),
        (MonthPicker, _DAY, '"2026-11"'),
        (TimePicker, dt.time(9, 5), '"09:05"'),
        (DateRangePicker, (_DAY, _DAY), '["2026-11-09", "2026-11-09"]'),
        (DatePicker, "2026-11-09", '"2026-11-09"'),
    ],
)
def test_set_carries_the_iso_form(cls: type, value: object, expected: str) -> None:
    with render_isolated():
        command = cls().set(value)
    assert expected in command


def test_a_range_refuses_what_is_not_a_pair() -> None:
    with render_isolated(), pytest.raises(ComponentUsageError, match="pair"):
        DateRangePicker().set(_DAY)


class Status(enum.Enum):
    DONE = "done"


@pytest.mark.parametrize("cls", [Select, Combobox])
def test_a_choice_is_set_to_the_member_its_option_holds(cls: type) -> None:
    with render_isolated():
        one = cls(options=list(Status)).set(Status.DONE)
        several = cls(options=list(Status), multiple=True).set([Status.DONE])
    assert '"done"' in one and '["done"]' in several


def test_a_radio_group_too() -> None:
    with render_isolated():
        assert '"done"' in RadioGroup(name="s").set(Status.DONE)


def test_a_member_reads_as_its_value_whatever_the_shape_of_its_option() -> None:
    assert normalise_option(Status.DONE) == (Status.DONE, "done", False)
    assert normalise_option({"value": Status.DONE}) == (Status.DONE, "done", False)
    assert normalise_option((Status.DONE, "Finished")) == (Status.DONE, "Finished", False)
