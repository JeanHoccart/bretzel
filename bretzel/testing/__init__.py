"""Test an app without a browser: :class:`Visitor` uses it as a person does.

::

    from bretzel.testing import Visitor

    def test_add_a_task():
        with Visitor(app) as v:
            v.open("/tasks")
            v.fill("Title", "Buy bread")
            v.click("Add")
            v.should_see("Buy bread")

It plays the runtime's part of the wire in the test's process, so a test
runs in a fraction of a second. What only a browser shows — JavaScript,
CSS, layout — stays a browser's to check (``bretzel probe``).
"""

from __future__ import annotations

from bretzel.testing._errors import (
    AmbiguousMatchError,
    ClientOnlyGestureError,
    NoMatchError,
    VisitorError,
)
from bretzel.testing._visitor import Visitor

__all__ = [
    "AmbiguousMatchError",
    "ClientOnlyGestureError",
    "NoMatchError",
    "Visitor",
    "VisitorError",
]
