"""An app writes its own component, and an AI is told it can.

The way existed — ``Component`` is the class every ``ui.*`` subclasses —
but nothing led to it: ``describe Component`` answered "not found", the
index said nothing, and the plugin's skill told an AI to stop and report
the missing component. On a 7 000-line app, every missing piece was
written down as a framework gap instead of being written.

Three verdicts: the class is public where an app imports from
(``bretzel``), an app-defined subclass renders with its children, and
the two doors an AI reads first (the index, the card) point to it.

Then its theme. ``Theme(components={"test_app_step": …})`` was refused
at startup ("no component has this theme key"), and ``bretzel check``
said the same: the vocabulary knew the framework and the installed
packages, not the app. And a component of the app that took a framework
key (``step``) passed in silence, until its first override was judged
against ``ui.step``'s slots. Both are closed here, each with its licit
side.
"""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any, ClassVar

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel, Component, page, reactive_prop, ui
from bretzel.components.base import ComponentDefinitionError
from bretzel.core import Element
from bretzel.testing import Visitor
from bretzel.theme import Theme


class Step(Component):
    # A numbered step: a round number, then what is put inside.
    THEME: ClassVar[dict[str, Any]] = {"slots": {
        "root": "flex items-start gap-3",
        "number": "grid size-7 shrink-0 place-items-center rounded-full bg-primary",
        "body": "min-w-0 flex-1",
    }}
    THEME_KEY: ClassVar[str] = "test_app_step"

    number: int = reactive_prop(default=1, emit_attr=False)

    def render(self) -> Element:
        attrs = {**self.emit_attrs(), "class": self.compose_class("root")}
        number = Element(tag="span", attrs={"class": self.slot_class("number")},
                         children=(self.emit_text_slot(str(self.number)),))
        body = Element(tag="div", attrs={"class": self.slot_class("body")},
                       children=self._render_children())
        return Element(tag=self._tag, attrs=attrs, children=(number, body))


@page("/steps")
def steps() -> None:
    with Step(number=7, id="first"):
        ui.text("Install the package")


app = Bretzel(secret_key="c" * 32, mode="dev")
app.include(steps)


def test_the_class_is_where_an_app_imports_from() -> None:
    from bretzel.components.base import Component as BaseComponent
    from bretzel.components.base import reactive_prop as base_reactive_prop

    assert Component is BaseComponent
    assert reactive_prop is base_reactive_prop


def test_an_app_component_renders_its_children() -> None:
    with Visitor(app) as visitor:
        visitor.open("/steps")
        visitor.should_see("7", within="#first")
        visitor.should_see("Install the package", within="#first")


def test_the_index_points_to_it() -> None:
    from bretzel.introspect.emit.text import render_index

    header = render_index().split("\nui.", 1)[0]
    assert "describe Component" in header, header
    assert "describe AnyWidget" in header, header


def test_the_card_says_an_app_writes_one() -> None:
    from bretzel.introspect.symbols import describe_symbol

    card = describe_symbol("Component")
    assert card.module == "bretzel"
    assert "the app writes one" in (card.doc or ""), card.doc


@page("/themed")
def themed() -> None:
    with Step(number=3, id="themed"):
        ui.text("Run it")


def test_the_app_themes_its_own_component() -> None:
    """Through the real startup, which judges the theme first."""
    themed_app = Bretzel(
        secret_key="d" * 32,
        mode="dev",
        theme=Theme(components={"test_app_step": {"slots": {"number": "bg-success"}}}),
    )
    themed_app.include(themed)
    with TestClient(themed_app) as client:
        html = client.get("/themed").text
    assert "bg-success" in html, "the override did not reach the app's component"


def test_an_unknown_slot_of_it_is_still_refused() -> None:
    """The validator learns the app's key; it does not stop judging it."""
    typo_app = Bretzel(
        secret_key="e" * 32,
        mode="dev",
        theme=Theme(components={"test_app_step": {"slots": {
            "numbr": "bg-success",  # bretzel: allow unknown-theme-vocabulary — the typo refused
        }}}),
    )
    typo_app.include(themed)
    with pytest.raises(Exception) as raised, TestClient(typo_app):
        pass
    assert "numbr" in str(raised.value)


def test_a_framework_key_is_refused_at_the_class() -> None:
    with pytest.raises(ComponentDefinitionError) as raised:

        class Taken(Component):
            THEME: ClassVar[dict[str, Any]] = {"slots": {"root": "flex"}}
            THEME_KEY: ClassVar[str] = "step"

    message = str(raised.value)
    assert "'step'" in message and "Taken" in message, message
    assert "'tests_step'" in message, "the message names a free key to take"


def test_a_framework_component_extended_keeps_its_key() -> None:
    """Licit side: a subclass of ``Card`` is a card, under ``card``."""
    from bretzel.components.layout.card.card import Card

    class RoundCard(Card):
        THEME: ClassVar[dict[str, Any]] = {**Card.THEME}
        THEME_KEY: ClassVar[str] = "card"

    assert RoundCard.THEME_KEY == "card"


APP_SOURCE = """
    from typing import Any, ClassVar

    from bretzel import Component
    from bretzel.theme import Theme

    class Step(Component):
        THEME: ClassVar[dict[str, Any]] = {"slots": {"root": "flex", "number": "grid"}}
        THEME_KEY: ClassVar[str] = "lint_app_step"

    THEME = Theme(components={"lint_app_step": {"slots": {%s: "bg-success"}}})
"""


def lint_findings(tmp_path: Path, slot: str) -> list[str]:
    from bretzel.lint import run

    (tmp_path / "main.py").write_text(
        textwrap.dedent(APP_SOURCE % repr(slot)), encoding="utf-8"
    )
    report = run([tmp_path], rules=("unknown-theme-vocabulary",))
    return [finding.message for finding in report.findings]


def test_check_knows_the_app_key(tmp_path: Path) -> None:
    assert lint_findings(tmp_path, "number") == []


def test_check_still_refuses_an_unknown_slot_of_it(tmp_path: Path) -> None:
    findings = lint_findings(tmp_path, "numbr")
    assert len(findings) == 1 and "numbr" in findings[0], findings
