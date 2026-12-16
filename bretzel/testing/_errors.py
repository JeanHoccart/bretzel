"""The visitor's refusals.

Each is an :class:`AssertionError`: a test that meets one fails, it does
not error. Their messages are written for whoever reads the failure —
often an AI — to correct the test or the app without opening a browser:
what was asked, where, and what the page offers instead.
"""

from __future__ import annotations


class VisitorError(AssertionError):
    """A gesture or a check of a :class:`~bretzel.testing.Visitor` failed."""


class NoMatchError(VisitorError):
    """No element on the page answers to the name given.

    The message lists the names the page does offer for that gesture."""


class AmbiguousMatchError(VisitorError):
    """Several elements answer to the name given.

    The message lists them, each with the ``within=`` that would pick it."""


class ClientOnlyGestureError(VisitorError):
    """The gesture sends nothing to the server: it only runs browser code,
    or does nothing at all. The visitor runs no JavaScript, so it cannot
    say what the gesture does — a browser can (``bretzel probe``)."""
