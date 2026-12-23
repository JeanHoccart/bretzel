"""Un champ de ``ClientState`` tient une date, un ``Decimal``, un ``Enum``.

La page sort leur forme écrite dans l'enveloppe, le navigateur la renvoie
avec l'action, et le handler relit le type déclaré.
"""

from __future__ import annotations

import datetime
import decimal
import enum

from bretzel import Bretzel, page, ui
from bretzel.state import ClientState, field
from bretzel.testing import Visitor


class Step(enum.Enum):
    OPEN = "open"
    DONE = "done"


class Draft(ClientState):
    day: datetime.date = field(default=datetime.date(2026, 1, 2))
    price: decimal.Decimal = field(default=decimal.Decimal("0.10"))
    step: Step = field(default=Step.OPEN)


SEEN: list[tuple[object, ...]] = []


def read() -> None:
    draft = Draft()
    SEEN.append((draft.day, draft.price, draft.step))


def finish() -> None:
    draft = Draft()
    draft.day, draft.step = datetime.date(2027, 3, 4), Step.DONE


@page("/draft")
def draft_page() -> None:
    draft = Draft()
    ui.date_picker(value=draft.day)
    ui.text("done", visible=draft.step == Step.DONE)
    ui.button("Read", on_click=read)
    ui.button("Finish", on_click=finish)


def test_the_types_make_the_round_trip() -> None:
    app = Bretzel(secret_key="d" * 32)
    app.include([draft_page])
    SEEN.clear()
    with Visitor(app) as visitor:
        visitor.open("/draft")
        visitor.click("Read")
        visitor.click("Finish")
        visitor.click("Read")
    assert SEEN == [
        (datetime.date(2026, 1, 2), decimal.Decimal("0.10"), Step.OPEN),
        (datetime.date(2027, 3, 4), decimal.Decimal("0.10"), Step.DONE),
    ]
