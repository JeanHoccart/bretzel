"""A retired framework name says what replaced it — in `describe` and in `check`.

``check`` refused ``from bretzel.state import follow`` with « `bretzel
describe follow` finds what it became », and ``describe`` answered « not
found »: a promise that led nowhere (reported on 2026-11-23).
"""

from __future__ import annotations

from pathlib import Path

from bretzel.introspect import _unknown_message
from bretzel.introspect.retired import RETIRED
from bretzel.lint import run


def test_describe_gives_the_replacement() -> None:
    assert "Topic" in _unknown_message("follow")


def test_check_gives_the_replacement(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("from bretzel.state import follow\n", encoding="utf-8")
    hints = [f.hint for f in run([tmp_path], rules=("unknown-kwarg",)).findings]
    assert hints == [RETIRED["follow"]], hints


def test_a_retired_name_is_really_gone() -> None:
    """A name back in the framework must leave the table, or it lies."""
    import bretzel
    import bretzel.state

    assert not [n for n in RETIRED if hasattr(bretzel, n) or hasattr(bretzel.state, n)]
