"""``bretzel describe`` with no name: one line per ``ui.*``, in columns.

The name column was as wide as the longest name plus three, and the
``ui.`` prefix is three: the longest name, ``ui.sidebar_footer_item``,
touched its family (``ui.sidebar_footer_itemnavigation``), and a reader —
or a model splitting on spaces — read one word."""

from __future__ import annotations

from bretzel.introspect import ComponentInfo, describe_components
from bretzel.introspect.emit.text import render_index


def test_every_name_stands_apart_from_its_family() -> None:
    lines = render_index(full=False).splitlines()
    components = [i for i in describe_components() if isinstance(i, ComponentInfo)]
    assert len(components) >= 100
    for info in components:
        line = next(line for line in lines if line.startswith(f"ui.{info.ui_name} "))
        assert line.split()[:2] == [f"ui.{info.ui_name}", info.family], line
