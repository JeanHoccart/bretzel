"""``ui.mark``: the ``<mark>`` element, a highlighted run inside a line of text.

A component of its own, not a ``ui.text`` modifier: it is a different HTML
element, which assistive technology reads as highlighted, and its colour is
a background the line around it does not have.
"""

from bretzel.components.primitives.mark.mark import Mark
from bretzel.components.primitives.mark.theme import MARK_THEME

__all__ = ["MARK_THEME", "Mark"]
