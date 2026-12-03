"""A posted form: the last value of each name, and every value of a repeated one.

A name comes back several times in two cases, which want opposite
readings:

- a group of boxes that share a ``name`` and each carry a ``value=``: the
  ticked ones all leave, and the reader wants them all;
- a server-bound box and its hidden ``"false"`` companion
  (``inputs/_checkable.py``): both leave when it is ticked, and the reader
  wants the last.

So the form is a ``dict`` of the LAST value — what every scalar reader
has always read — and keeps the earlier ones aside, in ``repeated``. A
reader whose declared type is a sequence asks :func:`every_value`
(``state/_wire_name.py``). A parse that keeps only the last brings a
group of boxes back as one.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

__all__ = ["FormFields", "every_value"]


class FormFields(dict[str, Any]):
    """``{name: last value}``, with ``repeated[name]`` = every value, in
    order, for a name sent more than once."""

    __slots__ = ("repeated",)

    def __init__(self, pairs: Iterable[tuple[str, Any]] = ()) -> None:
        super().__init__()
        self.repeated: dict[str, list[Any]] = {}
        for name, value in pairs:
            if name in self:
                self.repeated.setdefault(name, [self[name]]).append(value)
            self[name] = value


def every_value(form: Mapping[str, Any], name: str) -> list[Any]:
    """Every value sent under ``name``, in order — ``[]`` when absent."""
    repeated = getattr(form, "repeated", {}).get(name)
    if repeated is not None:
        return list(repeated)
    return [form[name]] if name in form else []
