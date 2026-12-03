"""A ``NaN`` in a chart is a hole, an infinity a said error — never ``nan``.

``float()`` takes ``NaN`` and the infinities, and they went on into the
drawing: ``nan`` in a path, a bar's ``y``, a literal of a ``bz-*``
expression (a broken curve, a ``ReferenceError`` at each hover), or a 500
for the whole page when the ``NaN`` came first. ``NaN`` is the missing
value of pandas and numpy: where a chart takes holes (``None``), it is one.
"""

from __future__ import annotations

import math
import re

import pytest

from bretzel import ui
from bretzel.components.base import ComponentUsageError
from bretzel.components.base.testing import render_isolated
from bretzel.core.serialize import serialize

NAN = math.nan


def render_html(make) -> str:
    with render_isolated():
        return serialize(make().render())


def _no_nan(html: str) -> None:
    assert not re.search(r"\bnan\b|\binf\b|Infinity", html, re.I), (
        re.search(r".{40}(nan|inf|Infinity).{40}", html, re.I | re.S).group(0))


@pytest.mark.parametrize("where", ["first", "middle", "last"])
def test_a_line_takes_nan_as_a_hole(where: str) -> None:
    ys = {"first": [NAN, 2.0, 3.0, 4.0], "middle": [1.0, NAN, 3.0, 4.0],
          "last": [1.0, 2.0, 3.0, NAN]}[where]
    _no_nan(render_html(lambda: ui.line_chart(list(enumerate(ys)))))


@pytest.mark.parametrize("make", [
    lambda: ui.line_chart([(1, 1.0), (2, math.inf)]),
    # A scatter takes no hole (None is refused too): a NaN is said.
    lambda: ui.scatter_chart([(1, 1.0), (2, NAN), (3, 3.0)]),
    lambda: ui.bar_chart([("a", 1.0), ("b", NAN)]),
    lambda: ui.bar_chart([("a", 1.0), ("b", -math.inf)]),
    lambda: ui.pie_chart([("a", 1.0), ("b", NAN)]),
    lambda: ui.histogram([1.0, 2.0, NAN]),
    lambda: ui.stat("Sales", value=math.inf),
    lambda: ui.stat("Sales", value=10, target=NAN),
])
def test_what_cannot_be_a_hole_is_said(make) -> None:
    with pytest.raises(ComponentUsageError):
        render_html(make)


def test_a_stat_without_a_value_renders() -> None:
    _no_nan(render_html(lambda: ui.stat("Sales", value=NAN)))
