"""The rows a table does not rebuild.

A ``ui.table`` (and the ``ui.datatable`` built on it) renders its rows
itself: for each one, the framework calls each column's ``render=`` and
puts the cells together. When an action redraws the list, most rows have
not moved — changing one ticket's status in a list of fifty rebuilt
fifty. So each cell of a keyed row is taken back as its last render
gave it when nothing it depends on moved:

- the row itself (a print of its value), the language;
- its column (its field and its ``render=``, closures included) and the
  cell's class — kept by that print, so a table that shows other columns
  (a side panel opens and hides two) takes back the cells of the columns
  it still shows;
- every field of server state the cell read, by value.

Taken back, its reads are replayed into the zone being rendered (the
zone keeps following them) and its stamps are made again for this render
(``data-bz-ts`` and ``data-bz-sig``: an ``@idempotent`` handler keys on
them).

What the page must carry for the cell travels with it: the shared parts
its hosts name (``render/shared_parts.py``) and the client states it is
bound to are put back in the request when it is taken back — the page may
show no other cell that needs them.

A cell is not kept when its build left another trace in the request (a
state obtained for the first time, a zone of its own, a header): skipping
its build would skip that trace. Nor when it read a state whole or under a
``key=``, or when its row or its column has no stable print.

A cell is served to every session when all it depends on is the same for
everyone: the row, the language, the column, fields of an ``AppState``.
One that read a state of another scope, or something of its session the
tracking does not follow (``Reads.session``), is kept for its session
only: shared, user B would get the cell built for A.

In dev the memo checks instead of serving: the cell is rebuilt, and a
difference raises, naming the row — a ``render=`` that reads what the
tracking does not see (the time, a query, a global) would otherwise be
served stale in production, in silence.
"""

from __future__ import annotations

import dataclasses
import datetime
import decimal
import enum
import inspect
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from bretzel.core.serialize import serialize
from bretzel.core.tracking import TRACKER, Reads
from bretzel.core.tree import Element, FragmentNode, Node
from bretzel.render.canon import Canon
from bretzel.render.shared_parts import PART_ATTR
from bretzel.runtime.protocol import DATA_BZ_SIG, DATA_BZ_TS, posted_action, posted_args
from bretzel.state.scopes import AUDIENCES
from bretzel.state.scopes.client import ClientState

#: Cells kept for the whole app, every session together, most recent last.
#: A kept cell is its tree, its reads and its stamp sites, with the
#: attribute strings, names read and sites equal to another cell's shared
#: through one :class:`Canon`. 10 240 cells (a thousand ten-column rows)
#: bound the memo whatever the number of users — at the weight per cell
#: ``tests/consistency/test_the_render_caches_weigh_what_they_say.py``
#: measures and holds (``CELL_BYTES``: ~25 MB at the bound). The least
#: recently rendered go first, so a user who acts keeps their rows — and a
#: column no longer shown leaves in its turn.
MAX_CELLS = 10_240

#: What betrays a print that changes at every render: ``<object at 0x…>``.
_ADDRESS = " at 0x"

#: Where a kept cell carries a render's stamp: the path of child indices to
#: the element, and the ``(action id, args blob)`` it signs — ``None`` for
#: a timestamp alone.
_Site = tuple[tuple[int, ...], "tuple[str, str] | None"]


class RowMismatchError(RuntimeError):
    """In dev: a row taken back differs from the row rebuilt."""


@dataclass(frozen=True, slots=True)
class _Cell:
    """One cell as its last build gave it: its row's inputs, what it read."""

    inputs: tuple[Any, ...]
    values: frozenset[tuple[type, str, str]]
    reads: Reads
    node: Node
    sites: tuple[_Site, ...]
    #: The shared parts its hosts name, by key.
    parts: tuple[tuple[str, Any], ...] = ()


#: The classes a kept cell read whole: none (such a cell is not kept), so
#: one empty set for all instead of one each.
_NONE_WHOLE: frozenset[type] = frozenset()

#: Restamped at each take-back (:func:`_stamped_again`): unique to a render,
#: nothing to share.
_RESTAMPED = frozenset((DATA_BZ_SIG, DATA_BZ_TS))


def _shared(cell: _Cell, canon: Canon) -> _Cell:
    """``cell`` as the memo keeps it: each value :func:`_held` names taken
    from ``canon``, and its reads without their owner (the zone of the
    render that built it — the replay records into the zone rendering now).
    The tree's attributes are replaced in place by equal strings: it renders
    and hashes the same, and it was just built — no other request holds it."""
    take = canon.take
    reads = cell.reads
    if reads.sites is None:  # debug keeps where each read happened: not shared
        reads = Reads()
        reads.fields = {cls: take(frozenset(names)) for cls, names in cell.reads.fields.items()}
        reads.whole = _NONE_WHOLE  # type: ignore[assignment]  # replay only reads it
        reads.session = cell.reads.session
    for attrs in _attr_dicts(cell.node):
        for name, value in attrs.items():
            if type(value) is str and name not in _RESTAMPED:
                attrs[name] = take(value)
    return _Cell(cell.inputs, take(cell.values), reads, cell.node, take(cell.sites),
                 cell.parts)


def _held(cell: Any) -> Iterator[Hashable]:
    """Every value :func:`_shared` took from the canon for ``cell``."""
    if not isinstance(cell, _Cell):
        return
    yield cell.values
    yield cell.sites
    if cell.reads.sites is None:
        yield from cell.reads.fields.values()
    for attrs in _attr_dicts(cell.node):
        for name, value in attrs.items():
            if type(value) is str and name not in _RESTAMPED:
                yield value


def _attr_dicts(node: Node) -> Iterator[dict[str, Any]]:
    """The attributes of each element of ``node``'s tree."""
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, Element):
            yield current.attrs
        if isinstance(current, (Element, FragmentNode)):
            stack.extend(current.children)


class RowMemo:
    """The cells last rendered, shared or per session. Owned by the application
    (``Bretzel.row_memo``), never by the module; bounded by cells.

    What a cell holds equal to another — a class string, a stamp site, the
    names it read — is kept once, in its ``_canon`` (``render/canon.py``).

    Locked: the zones of a request, and requests side by side, render in
    the threads of the pool — read then moved without the lock, an entry
    another thread evicts in between raises ``KeyError``."""

    def __init__(self, max_cells: int = MAX_CELLS) -> None:
        self._cells: OrderedDict[Hashable, Any] = OrderedDict()
        self._max = max_cells
        self._lock = threading.Lock()
        self._canon = Canon()
        #: The shared parts the cells name, one copy for all: a key is the
        #: hash of its content, so a page has a handful, whatever the rows.
        self._parts: dict[str, Any] = {}

    def get(self, key: Hashable) -> Any:
        with self._lock:
            kept = self._cells.get(key)
            if kept is not None:
                self._cells.move_to_end(key)
            return kept

    def put(self, key: Hashable, kept: Any) -> None:
        # The trees are walked outside the lock: the new cell is this
        # thread's alone, and a count a race gets wrong costs only sharing
        # (``render/canon.py``).
        if isinstance(kept, _Cell):
            kept = _shared(kept, self._canon)
            if kept.parts:
                kept = replace(kept, parts=tuple(
                    (name, self._parts.setdefault(name, part)) for name, part in kept.parts))
        with self._lock:
            gone = [self._cells.get(key)]
            self._cells[key] = kept
            self._cells.move_to_end(key)
            while len(self._cells) > self._max:
                gone.append(self._cells.popitem(last=False)[1])
        for cell in gone:
            for value in _held(cell):
                self._canon.drop(value)


#: Values whose ``repr`` IS their content.
_PLAIN = (str, int, float, bytes, type(None), decimal.Decimal, datetime.date,
          datetime.time, datetime.timedelta, uuid.UUID, enum.Enum)

#: The exact types of a row's fields that let a dict row print in one
#: ``repr`` — the common row, printed at C speed.
_FAST = frozenset({str, int, float, bool, bytes, type(None), decimal.Decimal,
                   datetime.date, datetime.datetime, datetime.time, uuid.UUID})


class _OpaqueError(Exception):
    """A value with no print that two renders of the same data share."""


def _shown(value: Any, depth: int = 0) -> str:
    """A print made of the value's CONTENT, never of its ``repr`` alone.

    The ``repr`` of an ORM row names its key (``<Ticket: 5>``, Tortoise;
    ``Ticket object (5)``, Django), and a ``__repr__`` or a dataclass
    field ``repr=False`` may leave a field out: two renders of the same
    key with another status printed the same, and the memo served the old
    cells, for the session. So: a plain value by its ``repr``, a container
    by its items, a record (dataclass, ``sqlite3.Row``, pydantic) by its
    fields — and :class:`_OpaqueError` for any other object, whose row is
    then not kept: an ORM model, a ``__slots__`` class, a property over a
    private attribute have no print the memo can trust.
    """
    if depth > 8:
        raise _OpaqueError
    deeper = depth + 1
    if type(value) is dict and all(
            type(k) in _FAST and type(v) in _FAST for k, v in value.items()):
        return repr(sorted(value.items(), key=lambda kv: str(kv[0])))
    if isinstance(value, _PLAIN):
        return repr(value)
    if isinstance(value, Mapping):
        return "{" + ", ".join(sorted(
            f"{_shown(k, deeper)}: {_shown(v, deeper)}" for k, v in value.items())) + "}"
    if isinstance(value, (list, tuple)):
        return f"{type(value).__name__}(" + ", ".join(_shown(v, deeper) for v in value) + ")"
    if isinstance(value, (set, frozenset)):
        return "{" + ", ".join(sorted(_shown(v, deeper) for v in value)) + "}"
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return type(value).__name__ + _shown(
            {f.name: getattr(value, f.name) for f in dataclasses.fields(value)}, deeper)
    if hasattr(value, "keys") and callable(value.keys):  # sqlite3.Row & co.
        try:  # a Row iterates its values, not its names
            names = value.keys()
            fields = {k: value[k] for k in names}
        except Exception:
            raise _OpaqueError from None
        return _shown(fields, deeper)
    dump = getattr(value, "model_dump", None)  # pydantic
    if callable(dump):
        # The attributes: a field ``exclude=True`` or a private attribute is
        # out of the dump, and a cell may show it. The dump costs twice as
        # much and adds only what the class computes or writes its own way.
        own = getattr(type(value), "__pydantic_decorators__", None)
        dumped = dump() if own is None or (
            own.computed_fields or own.field_serializers or own.model_serializers) else None
        return type(value).__name__ + _shown(
            [dumped, dict(vars(value)), getattr(value, "__pydantic_extra__", None),
             getattr(value, "__pydantic_private__", None)], deeper)
    raise _OpaqueError


def print_of(value: Any) -> str | None:
    """A print of a row's value that two renders of the same data share,
    or ``None`` when there is none (:func:`_shown`)."""
    try:
        return _shown(value)
    except _OpaqueError:
        return None


def columns_print(columns: Any) -> str | None:
    """A print of the columns: their fields, and each ``render=`` by its
    code, its defaults, what its closure holds and, for a bound method
    (``Money(unit).cell``), its object — a ``render=`` whose object changed
    rendered the old unit."""
    parts = []
    try:
        for col in columns:
            render = col.render
            if render is not None:
                held, function = ((render.__self__, render.__func__)
                                  if inspect.ismethod(render) else (None, render))
                code = getattr(function, "__code__", None)
                if code is None:
                    return None
                closure = tuple(c.cell_contents for c in (function.__closure__ or ()))
                parts.append((id(code), _shown(closure), _shown(function.__defaults__),
                              _shown(function.__kwdefaults__), _shown(held)))
            parts.append(repr(replace(col, render=None)))
    except _OpaqueError:
        return None
    shown = repr(parts)
    return None if _ADDRESS in shown else shown


def row_cells(
    ctx: Any,
    row_id: str,
    inputs: tuple[Any, ...],
    columns: Sequence[tuple[str | None, Callable[[], Node]]],
    values: dict[tuple[type, str], str] | None = None,
) -> tuple[Node, ...]:
    """The cells of the row ``row_id``, one per ``(print, build)`` of
    ``columns``: each taken back when nothing it depends on moved, else
    built.

    A cell is kept by the print of its column (its field, its ``render=``,
    its class): a table whose columns change — a side panel that opens and
    hides two of them, a phone that shows four — takes back the cells of
    the columns it still shows, and builds only the others. A column with
    no print (``None``) is built every time.

    ``values``: the field values already read by this table's render,
    shared by its rows — fifty rows read the same few fields, and reading
    them again for each cell was most of the memo's own time. A cell's
    ``render=`` does not write a state; if one did, the dev check names it
    like any impure row."""
    memo = getattr(ctx.app, "row_memo", None)
    if memo is None or not ctx.session_id or None in inputs:
        return tuple(build() for _, build in columns)
    if values is None:
        values = {}
    dev = getattr(getattr(ctx.app, "config", None), "is_dev", False)
    owner = TRACKER.recording_owner()
    traces = None
    out: list[Node] = []
    for shown, build in columns:
        # The cell kept for everyone, then the one kept for this session.
        shared, own = ("", ctx.lang, row_id, shown), (ctx.session_id, "", row_id, shown)
        kept = None if shown is None else next(
            (cell for key in (shared, own)
             if (cell := memo.get(key)) is not None and cell.inputs == inputs
             and (not cell.values or _values_of(cell.reads, values) == cell.values)), None)
        if kept is not None:
            # A cell that read nothing has nothing to replay.
            if kept.reads.fields or kept.reads.whole or kept.reads.session:
                TRACKER.replay(kept.reads)
            _carry_again(kept, ctx)
            node = _stamped_again(kept, ctx)
            if dev:
                _check(row_id, kept, node, build)
            out.append(node)
            continue
        # A build leaves no trace unless the request's collections grew
        # across it: the count after one cell is the count before the next.
        before = ctx.traces() if traces is None else traces
        with TRACKER.recording(owner) as reads:
            node = build()
        TRACKER.replay(reads)
        out.append(node)
        traces = ctx.traces()
        if shown is None:
            continue
        read = _values_of(reads, values)
        sites = _sites_of(node)
        if (read is not None and sites is not None and traces == before
                and not reads.keyed):
            private = reads.session or any(
                AUDIENCES.get(getattr(cls, "__scope__", "")) != "everyone" for cls in reads.fields)
            memo.put(own if private else shared, _Cell(inputs, read, reads, node, sites, _parts_of(node, ctx)))
    return tuple(out)


def _parts_of(node: Node, ctx: Any) -> tuple[tuple[str, Any], ...]:
    """The shared parts the hosts of ``node`` name."""
    shared = getattr(ctx, "shared_parts", None)
    if not shared:
        return ()
    keys = {attrs[PART_ATTR]: None for attrs in _attr_dicts(node) if PART_ATTR in attrs}
    return tuple((key, shared[key]) for key in keys if key in shared)


def _carry_again(kept: _Cell, ctx: Any) -> None:
    """Put back in the request what the page must carry for ``kept``: its
    shared parts, and the client states it is bound to (obtaining one is
    what puts it in the page's envelope)."""
    for key, part in kept.parts:
        ctx.shared_parts.setdefault(key, part)
    for cls in kept.reads.fields:
        if issubclass(cls, ClientState):
            cls()


def _check(row_id: str, kept: _Cell, node: Node, build: Callable[[], Node]) -> None:
    with TRACKER.recording(TRACKER.recording_owner()):
        fresh = build()
    if serialize(fresh) != serialize(node):
        read = sorted(f"{cls.__name__}.{name}" for cls, name, _ in kept.values)
        raise RowMismatchError(
            f"Row {row_id!r} renders differently with the same row, the same "
            f"columns and the same state ({', '.join(read) or 'no state read'}). "
            "A column's render= depends on something the framework does not follow — "
            "the time, a query, a global, the request read from the render context — so "
            "production would serve this row stale, or another user's. "
            "Pass that value in the row, or read it from a state."
        )


def _values_of(
    reads: Reads, known: dict[tuple[type, str], str],
) -> frozenset[tuple[type, str, str]] | None:
    """Each server-state field ``reads`` holds, with its value now; ``None``
    when they cannot be compared (a state read whole, an unreadable field).
    ``known``: the values this render has read already, filled here — a
    row whose fields are all known costs a few lookups, no state is
    obtained and nothing is sorted (a set compares without an order)."""
    if reads.whole:
        return None
    out: list[tuple[type, str, str]] = []
    missing: list[tuple[type, str]] = []
    for cls, names in reads.fields.items():
        # A client state renders as a binding: the row's HTML does not
        # depend on its value.
        if issubclass(cls, ClientState):
            continue
        for name in names:
            shown = known.get((cls, name))
            if shown is None:
                missing.append((cls, name))
            else:
                out.append((cls, name, shown))
    if missing:
        instances: dict[type, Any] = {}
        with TRACKER.untracked():
            for cls, name in missing:
                try:
                    if cls not in instances:
                        instances[cls] = cls()
                    shown = known[cls, name] = repr(getattr(instances[cls], name))
                except Exception:
                    return None
                out.append((cls, name, shown))
    return frozenset(out)


def _sites_of(cell: Node) -> tuple[_Site, ...] | None:
    """Every place the cell carries a render's stamp, or ``None`` when one of
    them is a signature that cannot be made again (not an action's)."""
    sites: list[_Site] = []
    stack: list[tuple[tuple[int, ...], Node]] = [((), cell)]
    while stack:
        path, node = stack.pop()
        if isinstance(node, Element) and (DATA_BZ_TS in node.attrs or DATA_BZ_SIG in node.attrs):
            action = posted_action(node.attrs)
            if DATA_BZ_SIG in node.attrs and action is None:
                return None
            sites.append((path, (action, posted_args(node.attrs)) if action else None))
        if isinstance(node, (Element, FragmentNode)):
            stack.extend(((*path, i), kid) for i, kid in enumerate(node.children))
    return tuple(sites)


def _stamped_again(kept: _Cell, ctx: Any) -> Node:
    """The kept cell with each stamp made for this render. Rebuilt only
    along the paths that lead to a stamp: a cell without one is returned as
    it was kept."""
    node = kept.node
    for path, action in kept.sites:
        node = _restamp(node, path, action, ctx)
    return node


def _restamp(node: Any, path: tuple[int, ...], action: tuple[str, str] | None, ctx: Any) -> Any:
    if path:
        kids = list(node.children)
        kids[path[0]] = _restamp(kids[path[0]], path[1:], action, ctx)
        return replace(node, children=tuple(kids))
    attrs = dict(node.attrs)
    if DATA_BZ_TS in attrs:
        attrs[DATA_BZ_TS] = ctx.render_ts
    if action is not None:
        attrs[DATA_BZ_SIG] = ctx.sign_action(*action)
    return replace(node, attrs=attrs)


__all__ = ["MAX_CELLS", "RowMemo", "RowMismatchError", "columns_print", "print_of", "row_cells"]
