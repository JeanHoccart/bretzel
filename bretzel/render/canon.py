"""One copy of each equal value a long-lived cache keeps.

A render builds its strings anew: the same Tailwind class, the same
``#bz-sink``, the same fingerprint of an identical badge come out as a
fresh object in every row of every session. A cache that keeps renders
(``row_memo``, ``zone_diff``'s ``ZoneMaps``) would keep each of them: on
a list that sessions share, nearly all its strings would be copies of
another.

:class:`Canon` hands back the copy it already holds of an equal value,
and counts who holds it: the cache takes each value it keeps and drops it
when it lets the entry go, so the table never outlives what refers to it.
A count that a race got wrong costs sharing or a few bytes, never a wrong
value: what is handed back is always equal to what was given.

Only values whose equality is their identity of content belong here —
``str``, ``bytes``, classes, and tuples / frozensets of them (a stamp
site's path of indices too: no bool can stand in it). ``1 == True``: a
number alone would come back as the other one.
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import TypeVar

V = TypeVar("V", bound=Hashable)


class Canon:
    """Equal values, kept once, with how many holders each has."""

    __slots__ = ("_kept",)

    def __init__(self) -> None:
        self._kept: dict[Hashable, list] = {}

    def take(self, value: V) -> V:
        """The shared copy of ``value`` — ``value`` itself the first time."""
        entry = self._kept.get(value)
        if entry is None:
            self._kept[value] = [value, 1]
            return value
        entry[1] += 1
        return entry[0]

    def drop(self, value: Hashable) -> None:
        """One holder of ``value`` less; the copy goes with the last one."""
        entry = self._kept.get(value)
        if entry is None:
            return
        entry[1] -= 1
        if entry[1] <= 0:
            self._kept.pop(value, None)
