"""``ClientState`` — typed state living in the browser.

The schema, the operator-overloaded :class:`ClientBinding` returned at
render time, and the mutation-helper sugar are all defined here.

How field access is resolved depends on the **render flag** held on a
context-local. When the render layer enters its scope ::

    with rendering_scope():
        # accessing my_state.field returns ClientBinding(...)
        ...

field access on a :class:`ClientState` instance produces a
:class:`ClientBinding` wrapper — components detect it and emit the right
``bz-attr:`` / ``bz-model`` attributes. Outside of that scope (typical
inside an action handler), the same access returns the raw value, so
server code can read what the client most-recently sent.
"""

from __future__ import annotations

import copy
import inspect
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from types import UnionType
from typing import (
    Annotated,
    Any,
    ClassVar,
    Final,
    Literal,
    NoReturn,
    Union,
    get_args,
    get_origin,
)

from bretzel.state.base import State
from bretzel.state.fields.descriptor import _RENDERING, Field
from bretzel.state.types import encode_value

# ───────────────────────────────────────────────────────────────────────────
# Persist modes — one axis only: how long the value survives.
#
#   "memory" (default) : JS RAM. Lost on reload (F5) and on close.
#   "session"          : sessionStorage. Survives reload, lost on close.
#   "local"            : localStorage. Survives everything.
# ───────────────────────────────────────────────────────────────────────────

PERSISTS: Final[tuple[str, ...]] = ("memory", "session", "local")
ClientPersist = Literal["memory", "session", "local"]


# ───────────────────────────────────────────────────────────────────────────
# Render-flag — when True, attribute access wraps in ClientBinding
# ───────────────────────────────────────────────────────────────────────────

@contextmanager
def rendering_scope() -> Iterator[None]:
    """Mark the active task as 'rendering'.

    Within this scope, :class:`ClientState` field reads return a
    :class:`ClientBinding`. The render layer enters this scope around
    every page / partial render so components see bindings, while action
    handlers run with the flag unset and see raw values.
    """
    token = _RENDERING.set(True)
    reads = UNSTAMPED_READS.set([])
    try:
        yield
    finally:
        UNSTAMPED_READS.reset(reads)
        _RENDERING.reset(token)


#: The server-state field reads of a render whose value went out unstamped
#: (``scopes/server.py``, ``FieldOrigin``), since the last component was
#: built. Opened and closed with :func:`rendering_scope`, so no read
#: outlives its render.
UNSTAMPED_READS: ContextVar[list[tuple[Any, str, Any]] | None] = ContextVar(
    "bz_unstamped_reads", default=None)


# ───────────────────────────────────────────────────────────────────────────
# Errors
# ───────────────────────────────────────────────────────────────────────────


class ReactivityError(RuntimeError):
    """Raised when a :class:`ClientBinding` is misused server-side.

    The classic case is ``if state.is_open: ...`` during render — the
    Python ``__bool__`` would freeze the value at server time and break
    client-side reactivity. We refuse it loudly with a clear hint.
    """


# ───────────────────────────────────────────────────────────────────────────
# JS literal serialisation
# ───────────────────────────────────────────────────────────────────────────


def _to_js(value: Any) -> str:
    """Convert a Python value to its JS-literal source form.

    Used everywhere a binding builds a ``bz-*`` client expression that
    mixes bindings and Python literals. ``ClientBinding`` operands serialise
    to their ``$bz.state.…`` path ; primitives go through ``json.dumps``
    so quoting and escaping are correct — copied first, which takes off the
    stamp of a server-state value read in a render (``str()`` of a stamped
    boolean is ``True``, no JavaScript word). An ``Enum``, a ``date`` go as
    the store holds them, so ``state.status == Status.DONE`` compares alike.
    """
    if isinstance(value, ClientBinding):
        return value.binding_path()
    if value is None or type(value) in _SCALARS:
        return json.dumps(value)
    value = encode_value(value)
    if isinstance(value, bool | int | float | str | list | tuple | dict):
        return json.dumps(copy.deepcopy(value))
    raise TypeError(
        f"Cannot embed {type(value).__name__} in a client expression. "
        "Allowed types : bool, int, float, str, list, tuple, dict, None, "
        "the types a state field stores (Enum, date, Decimal…), ClientBinding."
    )


#: The values whose truth and ``==`` JavaScript already gives as Python
#: does: ``!x`` and ``x === y`` are Python's ``not x`` and ``x == y`` on
#: them. A list or a dict is not one — ``[]`` is true in JS and two equal
#: lists are not ``===`` —, so the algebra sends those through ``$bz.py``.
_SCALARS: Final[tuple[type, ...]] = (bool, int, float, str)


def holds_scalars(type_: Any) -> bool:
    """Whether a field declared ``type_`` only ever holds a scalar (or
    ``None``): ``str``, ``int | None``, ``Literal["a", "b"]``. ``Any``, a
    container, a type left as a string: not known, so not scalar."""
    origin = get_origin(type_)
    if origin is Annotated:
        return holds_scalars(get_args(type_)[0])
    if origin is Union or origin is UnionType:
        return all(arg is type(None) or holds_scalars(arg) for arg in get_args(type_))
    if origin is Literal:
        return all(arg is None or isinstance(arg, _SCALARS) for arg in get_args(type_))
    return isinstance(type_, type) and issubclass(type_, _SCALARS)


def _plain(value: Any) -> bool:
    """Whether ``value``, a literal or a client value, is a scalar — its
    JS truth and ``===`` are Python's."""
    if isinstance(value, ClientBinding):
        return value.scalar
    return value is None or isinstance(value, _SCALARS)


def _text_arg(method: str, value: Any) -> str:
    """A text argument of ``method`` (``.startswith("Re:")``), as JS.

    A text or a client value; anything else is refused here, where Python
    itself would raise, rather than coerced to a string in the browser.
    """
    if isinstance(value, str | ClientBinding):
        return _to_js(value)
    raise ReactivityError(
        f"``.{method}()`` takes a text or a client value, not "
        f"{type(value).__name__} ({value!r})."
    )


def _index_arg(value: Any) -> str:
    """A slice bound: an ``int``, ``None`` or a client value."""
    if value is None or isinstance(value, ClientBinding) or (
        isinstance(value, int) and not isinstance(value, bool)
    ):
        return _to_js(value)
    raise ReactivityError(
        f"A slice bound is an int, None or a client value, not "
        f"{type(value).__name__} ({value!r})."
    )


#: ``.format(spec)``: the part of Python's format mini-language the
#: browser reproduces — an optional ``+``, the ``,`` thousands separator,
#: a precision, and one of three types.
_FORMAT_SPEC: Final = re.compile(
    r"(?P<sign>[+-]?)(?P<group>,?)(?:\.(?P<digits>\d+))?(?P<type>[fd%])"
)

_FORMAT_SUPPORTED: Final = (
    "supported: ``[+][,][.N]f`` (fixed, 6 decimals by default), "
    "``[+][,]d`` (integer), ``[+][,][.N]%`` (percent) — e.g. ``\",.2f\"``, "
    "``\"d\"``, ``\".1%\"``. The separators are the page's language's."
)


def _format_options(spec: Any) -> str:
    """``spec`` checked and turned into the runtime's arguments.

    Parsed once, here: the browser receives the type, the decimals, the
    grouping and the sign, never the spec — one parser, not two copies.
    """
    found = _FORMAT_SPEC.fullmatch(spec) if isinstance(spec, str) else None
    if found is None:
        raise ReactivityError(f"``.format({spec!r})``: not a spec the client formats — "
                              f"{_FORMAT_SUPPORTED}")
    kind = found["type"]
    if kind == "d" and found["digits"] is not None:
        raise ReactivityError(f"``.format({spec!r})``: an integer takes no precision "
                              f"(Python refuses it too) — {_FORMAT_SUPPORTED}")
    digits = 0 if kind == "d" else int(found["digits"] or 6)
    if digits > 20:
        raise ReactivityError(f"``.format({spec!r})``: at most 20 decimals.")
    return ", ".join((
        _to_js(kind), str(digits),
        _to_js(bool(found["group"])), _to_js(found["sign"] == "+"),
    ))


def _lookup_table(table: Any) -> str:
    """A literal ``dict`` as the runtime's list of pairs.

    Pairs rather than a JS object: an object's keys are strings, so
    ``{1: "low"}`` would also answer to ``"1"``. A key is compared by
    value, as Python does — except a ``bool``, which Python takes for
    ``1``/``0``, refused rather than mirrored.
    """
    if not isinstance(table, dict):
        raise ReactivityError(
            f"``.lookup()`` takes a dict literal ({{\"open\": \"Open\"}}), not "
            f"{type(table).__name__}."
        )
    pairs = []
    for key, value in table.items():
        if isinstance(key, bool) or not (key is None or isinstance(key, str | int | float)):
            raise ReactivityError(
                f"``.lookup()``: the key {key!r} is not a text, a number or None."
            )
        try:
            pairs.append(_to_js([key, value]))
        except (TypeError, ValueError):
            raise ReactivityError(
                f"``.lookup()``: the value for {key!r} is not a JSON value "
                f"({type(value).__name__}). The table is data written in the "
                f"code; a value read on the client goes in ``default=``."
            ) from None
    return "[" + ", ".join(pairs) + "]"


#: Method names the algebra retired, and what replaced them. Read by
#: ``ClientBinding.__getattr__`` — a call to an old name says what to write
#: rather than ``has no attribute``.
RENAMED_METHODS: Final[dict[str, str]] = {
    "push": "``.append(item)``, Python's name for adding at the end of a list",
    "to_fixed": (
        "``.format(\".2f\")``, Python's format mini-language — the separators "
        "follow the page's language"
    ),
}

#: ``.toggle()`` called without an item — distinct from ``None``, which a
#: list may hold.
_NO_ITEM: Final = object()


# ───────────────────────────────────────────────────────────────────────────
# ClientAction — what an ``on_*`` slot runs in the browser
# ───────────────────────────────────────────────────────────────────────────


class ClientAction(str):
    """A browser action the framework wrote: ``state.x.set(1)``,
    ``dialog.open()``, ``bretzel.copy(…)``, ``widget.send(…)``.

    A ``str`` so every consumer keeps reading it as the source it is; its
    own type so an ``on_*`` slot can tell it from JavaScript an app wrote
    (``on_click="alert(1)"``), which is refused
    (:func:`~bretzel.components.base.events.refuse_raw_script`). Joining
    two with ``+`` gives a plain ``str``, refused too: a list
    (``on_click=[a, b]``) runs them in order. JavaScript of an app's own
    goes in an :class:`~bretzel.AnyWidget` module.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return f"ClientAction({str.__repr__(self)})"


# ───────────────────────────────────────────────────────────────────────────
# ClientBinding — the wrapper returned by ClientState attribute access
# ───────────────────────────────────────────────────────────────────────────


class ClientBinding:
    """Wrapper carrying field metadata + the current server-side value."""

    __slots__ = (
        "class_name",
        "field_name",
        "instance_key",
        "scalar",
        "sends_to_server",
        "value",
    )

    def __init__(
        self,
        *,
        class_name: str,
        instance_key: str,
        field_name: str,
        value: Any,
        sends_to_server: bool = True,
        scalar: bool | None = None,
    ) -> None:
        self.class_name = class_name
        self.instance_key = instance_key
        self.field_name = field_name
        self.value = value
        #: The field holds a bool, a number, a text or ``None`` — read on
        #: its declared type (:func:`holds_scalars`), or else on the value
        #: at render. Then JS's ``!x`` and ``===`` already are Python's;
        #: otherwise the algebra goes through ``$bz.py.truth`` / ``eq``.
        self.scalar = isinstance(value, _SCALARS) if scalar is None else scalar
        #: Copied from ``ClientState.__send_to_server__`` at construction.
        #: The binding carries the NAME of its class, not the class — so
        #: without this copy, a consumer cannot know whether the field
        #: travels back. The only one that needs it is the two-way guard
        #: in ``Component.__init__``: binding a field the CLIENT writes to
        #: a state that does not travel back loses it silently. Default
        #: ``True`` — by far the majority case, and the safe value.
        self.sends_to_server = sends_to_server

    # ── Path serialisation ──────────────────────────────────────────────

    def serialize_path(self) -> str:
        """Short form for ``bz-attr:`` / ``bz-model`` HTML attributes.

        Format : ``ClassName.key.field``. The runtime prepends
        ``$bz.state.`` itself when interpreting these attributes.
        """
        return f"{self.class_name}.{self.instance_key}.{self.field_name}"

    def binding_path(self) -> str:
        """Full form for inline ``bz-*`` expressions (``bz-attr:disabled="…"``).

        Format : ``$bz.state.ClassName.key.field``. Use this whenever
        interpolating into a string passed as ``on_click="…"`` or other
        raw ``bz-*`` attributes.
        """
        return f"$bz.state.{self.serialize_path()}"

    def truth_path(self) -> str:
        """The JS of Python's ``bool(x)`` — what a condition reads
        (``visible=``, ``.then_else``): the path itself on a scalar, else
        through ``$bz.py.truth``, where ``[]`` and ``{}`` are false."""
        path = self.binding_path()
        return path if self.scalar else f"$bz.py.truth({path})"

    # ── Bool trap ──────────────────────────────────────────────────────

    def __bool__(self) -> bool:
        raise ReactivityError(
            "ClientBinding cannot be used in a Python boolean context. "
            f"You evaluated {self.binding_path()!r} in an `if`/`and`/`or` "
            "expression — this would freeze the value at server render "
            "time and break client-side reactivity. Use Tailwind data "
            "variants (e.g. `data-[active=true]:ring-primary`) and pass "
            "the binding through `data_active=state.field`, or hand the "
            "binding directly to a reactive_prop."
        )

    # ── F-string / str() trap ─────────────────────────────────────────
    #
    # The same footgun as ``__bool__`` : ``f"count : {state.count}"``
    # would freeze the binding's repr into a static string at server
    # render time. We refuse loudly with a clear hint so the dev sees
    # the right pattern instead of a silent Bretzel-internals leak.

    def __format__(self, format_spec: str) -> str:
        raise ReactivityError(
            f"ClientBinding cannot be interpolated into an f-string : "
            f"``f'… {{state.field}} …'`` would freeze the rendered text "
            f"at server-render time, breaking client-side reactivity. "
            f"Either : (a) pass the binding directly — ``ui.text(state.field)`` "
            f"— so the runtime emits ``bz-text=…``, OR (b) concatenate — "
            f"``ui.text('count : ' + state.field)`` stays one reactive text. "
            f"Path : {self.binding_path()}"
        )

    def __str__(self) -> str:
        # ``str(binding)`` is just as broken — same fix as f-string.
        raise ReactivityError(
            "ClientBinding cannot be coerced to str — use the binding "
            "directly in a component (``ui.text(state.field)``). "
            f"Path : {self.binding_path()}"
        )

    # ── Comparison operators → ClientExpression ────────────────────────
    #
    # ⚠️ INVARIANT — every operator of this algebra returns an ATOMIC
    # source: interpolable into a wider expression without re-associating.
    # A loose operator parenthesises its result; a member access or a call
    # (``x.length``) already is atomic. The why in detail and the gate:
    # ``tests/consistency/test_client_expression_atomic.py``.
    #
    # Scope: this algebra. A ``ClientExpression`` built by hand
    # (``meta/iteration/*``) serves as a TERMINAL value for ``visible=``
    # and is never an operand — parenthesising it would cost bytes per
    # rendered line and guarantee nothing more.

    # ``===`` is Python's ``==`` as soon as one side is a scalar; two
    # lists or dicts compare by value, through ``$bz.py.eq``.

    def __eq__(self, other: object) -> ClientExpression:  # type: ignore[override]
        if self.scalar or _plain(other):
            return ClientExpression(f"({self.binding_path()} === {_to_js(other)})")
        return ClientExpression(f"$bz.py.eq({self.binding_path()}, {_to_js(other)})")

    def __ne__(self, other: object) -> ClientExpression:  # type: ignore[override]
        if self.scalar or _plain(other):
            return ClientExpression(f"({self.binding_path()} !== {_to_js(other)})")
        return ClientExpression(f"(!$bz.py.eq({self.binding_path()}, {_to_js(other)}))")

    def __lt__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} < {_to_js(other)})")

    def __le__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} <= {_to_js(other)})")

    def __gt__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} > {_to_js(other)})")

    def __ge__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} >= {_to_js(other)})")

    # ── Arithmetic operators ──────────────────────────────────────────

    def __add__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} + {_to_js(other)})")

    def __radd__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({_to_js(other)} + {self.binding_path()})")

    def __sub__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} - {_to_js(other)})")

    def __rsub__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({_to_js(other)} - {self.binding_path()})")

    def __mul__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} * {_to_js(other)})")

    def __rmul__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({_to_js(other)} * {self.binding_path()})")

    def __truediv__(self, other: Any) -> ClientExpression:
        return ClientExpression(f"({self.binding_path()} / {_to_js(other)})")

    def __floordiv__(self, other: Any) -> ClientExpression:
        return ClientExpression(
            f"Math.floor({self.binding_path()} / {_to_js(other)})"
        )

    def __mod__(self, other: Any) -> ClientExpression:
        # Python's modulo takes the divisor's sign (``-7 % 3 == 2``); JS's
        # ``%`` takes the dividend's (``-1``).
        return ClientExpression(f"$bz.py.mod({self.binding_path()}, {_to_js(other)})")

    def __neg__(self) -> ClientExpression:
        return ClientExpression(f"(-{self.binding_path()})")

    def __abs__(self) -> ClientExpression:
        return ClientExpression(f"Math.abs({self.binding_path()})")

    def __round__(self, ndigits: int | None = None) -> ClientExpression:
        # Python rounds a tie to the even neighbour (``round(2.5) == 2``),
        # ``Math.round`` up.
        if ndigits is not None and (
            isinstance(ndigits, bool) or not isinstance(ndigits, int) or ndigits < 0
        ):
            raise ReactivityError(
                f"``round(x, {ndigits!r})``: the client rounds to a number of "
                f"decimals, an int from 0."
            )
        return ClientExpression(f"$bz.py.round({self.binding_path()}, {ndigits or 0})")

    # ── Logical operators ─────────────────────────────────────────────

    # Python's truth: ``[]`` and ``{}`` are false. ``x and y`` answers
    # one of its operands, as ``&&`` does — only the LEFT one is tested,
    # so only its kind picks JS's operator or ``$bz.py``'s.

    def __invert__(self) -> ClientExpression:
        # Parenthesised too: ``!x.length`` binds the ``.length`` before
        # the ``!``, so a bare ``!x`` gets eaten by a member access.
        return ClientExpression(f"(!{self.truth_path()})")

    def __and__(self, other: Any) -> ClientExpression:
        return _logical(self, "&&", "and_", other)

    def __or__(self, other: Any) -> ClientExpression:
        return _logical(self, "||", "or_", other)

    # ── Named accessors (alternative to operators, for clarity) ───────

    def eq(self, other: Any) -> ClientExpression:
        return self.__eq__(other)

    def ne(self, other: Any) -> ClientExpression:
        return self.__ne__(other)

    def lt(self, other: Any) -> ClientExpression:
        return self.__lt__(other)

    def le(self, other: Any) -> ClientExpression:
        return self.__le__(other)

    def gt(self, other: Any) -> ClientExpression:
        return self.__gt__(other)

    def ge(self, other: Any) -> ClientExpression:
        return self.__ge__(other)

    def not_(self) -> ClientExpression:
        return self.__invert__()

    def between(self, low: Any, high: Any) -> ClientExpression:
        path = self.binding_path()
        return ClientExpression(
            f"({path} >= {_to_js(low)} && {path} <= {_to_js(high)})"
        )

    def length(self) -> ClientExpression:
        """``len(x)``: the characters of a text (not its UTF-16 units),
        the items of a list, the keys of a dict; ``0`` when absent."""
        return ClientExpression(f"$bz.py.len({self.binding_path()})")

    def contains(self, item: Any) -> ClientExpression:
        """``item in x``: a substring of a text, an item of a list
        (compared by value), a key of a dict; ``False`` when absent."""
        return ClientExpression(
            f"$bz.py.contains({self.binding_path()}, {_to_js(item)})"
        )

    # ── Text — Python's str methods; an absent text reads ``""`` ──────

    def strip(self) -> ClientExpression:
        """``x.strip()``: without its leading and trailing whitespace."""
        return ClientExpression(f"$bz.py.strip({self.binding_path()})")

    def lower(self) -> ClientExpression:
        return ClientExpression(f"$bz.py.lower({self.binding_path()})")

    def upper(self) -> ClientExpression:
        return ClientExpression(f"$bz.py.upper({self.binding_path()})")

    def startswith(self, prefix: str | ClientBinding) -> ClientExpression:
        return ClientExpression(
            f"$bz.py.startswith({self.binding_path()}, {_text_arg('startswith', prefix)})"
        )

    def endswith(self, suffix: str | ClientBinding) -> ClientExpression:
        return ClientExpression(
            f"$bz.py.endswith({self.binding_path()}, {_text_arg('endswith', suffix)})"
        )

    def replace(self, old: str | ClientBinding, new: str | ClientBinding) -> ClientExpression:
        """``x.replace(old, new)``: every occurrence, as Python does."""
        return ClientExpression(
            f"$bz.py.replace({self.binding_path()}, {_text_arg('replace', old)}, "
            f"{_text_arg('replace', new)})"
        )

    def __getitem__(self, key: Any) -> ClientExpression:
        """``x[i]``, ``x[a:b]``, ``x["key"]`` — Python's indexing.

        A negative index counts from the end; a slice takes characters of
        a text and items of a list, out-of-range bounds clamped; a text key
        reads a dict. An index or a key that is not there gives ``None``
        rather than Python's error: the browser has nowhere to raise it.
        """
        path = self.binding_path()
        if isinstance(key, slice):
            if key.step not in (None, 1):
                raise ReactivityError(
                    f"``x[{key.start}:{key.stop}:{key.step}]``: the client slices "
                    f"without a step — ``x[a:b]``."
                )
            return ClientExpression(
                f"$bz.py.slice({path}, {_index_arg(key.start)}, {_index_arg(key.stop)})",
                scalar=self.scalar,
            )
        if isinstance(key, bool) or not isinstance(key, int | str | ClientBinding):
            raise ReactivityError(
                f"``x[{key!r}]``: an index is an int, a key a text, or a client value."
            )
        # A character of a text is a text; an item of a list, anything.
        return ClientExpression(f"$bz.py.item({path}, {_to_js(key)})", scalar=self.scalar)

    # The sequence protocol, closed: with ``__getitem__`` alone, Python
    # would iterate a binding (``for x in state.items``) by calling it
    # with 0, 1, 2… forever — every call returns an expression, none
    # raises IndexError.
    __iter__ = None

    def __contains__(self, item: object) -> NoReturn:
        raise ReactivityError(
            f"``{item!r} in {self.binding_path()}`` would be decided by Python "
            f"at render time. On the client: ``x.contains({item!r})``."
        )

    def lookup(self, table: dict[Any, Any], default: Any = None) -> ClientExpression:
        """``table.get(x, default)``: the value translated through a
        literal table — a status to its label, a code to its colour ::

            ui.text(ticket.status.lookup({"open": "Open", "done": "Closed"}, "?"))
        """
        return ClientExpression(
            f"$bz.py.lookup({self.binding_path()}, {_lookup_table(table)}, {_to_js(default)})",
            scalar=all(_plain(v) for v in (*table.values(), default)),
        )

    def format(self, spec: str) -> ClientExpression:
        """``format(x, spec)``: a number written with Python's format
        mini-language, the separators in the page's language (as Python's
        ``n``) — ``1 234,50`` in French, ``1,234.50`` in English ::

            ui.text(cart.total.format(",.2f"))

        Takes ``[+][,][.N]f``, ``[+][,]d`` and ``[+][,][.N]%``; any other
        spec is refused here. A tie rounds to the even digit, as Python
        does; ``d`` rounds a number that is not whole; an absent value or
        one that is not a number reads ``""``.
        """
        return ClientExpression(
            f"$bz.py.format({self.binding_path()}, {_format_options(spec)})"
        )

    def then_else(self, then: Any, otherwise: Any) -> ClientExpression:
        """Client-side ternary : ``cond ? then : otherwise``. Python can't
        overload ``a if cond else b``, so this is the way to derive a value
        from a condition without a raw ``ClientExpression`` ::

            ui.text((cart.count > 0).then_else("In cart", "Empty"))
        """
        return ClientExpression(
            f"({self.truth_path()} ? {_to_js(then)} : {_to_js(otherwise)})",
            scalar=_plain(then) and _plain(otherwise),
        )

    def join(self, sep: str = ", ", *, empty: str = "") -> ClientExpression:
        """Render a list binding as a ``sep``-joined string, falling back
        to ``empty`` when the list is empty / undefined.

        The Pythonic way to *display* a client list as text :

            ui.text(events.log.join("\\n", empty="(none yet)"))

        Null-guards the path (``|| []``) so it works before the store is
        first written.
        """
        path = self.binding_path()
        return ClientExpression(
            f"((({path} || []).join({_to_js(sep)})) || {_to_js(empty)})"
        )

    # ── Mutation helpers — return V3 client source ready for on_*=... ─
    #
    # Every helper REASSIGNS the path (``x = …``) rather than mutating in
    # place : V3 signals are identity-compared (Object.is), so an
    # in-place ``arr.push(x)`` keeps the same array reference and the
    # signal never fires — the bound view wouldn't update. Cf. traps.md
    # § "Les mutations en place doivent passer par les objets réactifs".

    def _require_list(self, call: str) -> None:
        """Refuse a list write on a field whose value is not a list.

        The value is the one read at render; ``None`` says nothing about
        the field's type, so it passes.
        """
        value = getattr(self, "value", None)
        if value is not None and not isinstance(value, list | tuple):
            raise ReactivityError(
                f"``{call}`` writes a list, and {self.binding_path()} holds "
                f"{type(value).__name__} ({value!r})."
            )

    def toggle(self, item: Any = _NO_ITEM) -> ClientAction:
        """``x.toggle()`` flips a bool; ``x.toggle(item)`` adds ``item`` to
        a list, or takes its first occurrence out if it is there."""
        path = self.binding_path()
        if item is _NO_ITEM:
            if isinstance(getattr(self, "value", None), list | tuple):
                raise ReactivityError(
                    f"``.toggle()`` flips a bool, and {path} holds a list: "
                    f"``.toggle(item)`` adds or removes ``item``."
                )
            return ClientAction(f"{path} = !{path}")
        self._require_list(f".toggle({item!r})")
        return ClientAction(f"{path} = $bz.py.toggled({path}, {_to_js(item)})")

    def increment(self, by: float = 1) -> ClientAction:
        return ClientAction(f"{self.binding_path()} += {_to_js(by)}")

    def decrement(self, by: float = 1) -> ClientAction:
        return ClientAction(f"{self.binding_path()} -= {_to_js(by)}")

    def set(self, value: Any) -> ClientAction:
        """``x.set(value)``: a literal, or an expression read on the
        client — ``f.query.set(f.query.strip())``."""
        return ClientAction(f"{self.binding_path()} = {_to_js(value)}")

    def append(self, item: Any) -> ClientAction:
        """``x.append(item)``: ``item`` added at the end of the list."""
        self._require_list(f".append({item!r})")
        # Reassign with a fresh array (spread + append) so the signal's
        # identity check sees a new reference and re-renders. ``|| []``
        # guards a null/undefined initial list.
        path = self.binding_path()
        return ClientAction(f"{path} = [...({path} || []), {_to_js(item)}]")

    def remove(self, item: Any) -> ClientAction:
        """``x.remove(item)``: the first occurrence of ``item`` taken out
        of the list. Unlike Python, an absent item is no error — the list
        stays as it is."""
        self._require_list(f".remove({item!r})")
        path = self.binding_path()
        return ClientAction(f"{path} = $bz.py.removed({path}, {_to_js(item)})")

    def clear(self) -> ClientAction:
        return ClientAction(f"{self.binding_path()} = []")

    # ── Retired names — say what to write instead ──────────────────────

    def __getattr__(self, name: str) -> NoReturn:
        # Only reached when normal lookup fails — an unset slot included,
        # hence the plain AttributeError for every other name.
        if name in RENAMED_METHODS:
            raise AttributeError(
                f"``.{name}()`` was renamed: write {RENAMED_METHODS[name]}.",
                name=name, obj=self,
            )
        raise AttributeError(
            f"{type(self).__name__!r} object has no attribute {name!r}",
            name=name, obj=self,
        )

    # ── Identity / repr ────────────────────────────────────────────────

    def __hash__(self) -> int:
        return hash(self.serialize_path())

    def __repr__(self) -> str:
        return f"ClientBinding({self.binding_path()})"


# ───────────────────────────────────────────────────────────────────────────
# ClientExpression — composable expression carrying only its JS source
# ───────────────────────────────────────────────────────────────────────────


class ClientExpression(ClientBinding):
    """What the algebra returns: a browser-side expression, as JS source.

    Internal: an app composes one from a binding (``state.n > 3``,
    ``state.subject.strip()``), never writes its JS. The framework builds
    some by hand for its own directives (``ui.pending``, the iteration
    helpers).
    """

    __slots__ = ("_expr",)

    #: The "no server value" sentinel — distinct from ``None``, which is
    #: a legitimate JS value (and falsy, so pre-setting ``display:none``
    #: on it would be correct, not neutral).
    _NO_SSR_VALUE: ClassVar[object] = object()

    def __init__(
        self, expr: str, *, ssr_value: Any = _NO_SSR_VALUE, scalar: bool = True
    ) -> None:
        # Bypass ClientBinding.__init__ — no field metadata for raw expressions.
        self._expr = expr
        #: Most results are scalars — a comparison, a length, a text. The
        #: algebra says ``False`` where one may be a list or a dict (an
        #: item, ``x | y``, a branch); a framework-built condition is JS,
        #: written with JS's truth.
        self.scalar = scalar
        if ssr_value is not ClientExpression._NO_SSR_VALUE:
            self.value = ssr_value

    def serialize_path(self) -> str:
        return self._expr

    def binding_path(self) -> str:
        return self._expr

    # ── The mutators, refused ─────────────────────────────────────────
    #
    # ⚠️ Inherited from :class:`ClientBinding`, they silently produced
    # INVALID JS: ``(state.a | state.b).set(3)`` emitted ``(…||…) = 3``, a
    # ``SyntaxError`` at browser bind time, and zero signal on the Python
    # side. An expression is a READ — there is no target to assign to.
    #
    # ``Component`` already guarded the other door (passing an expression
    # to a two-way prop, ``component.py``); the same mistake came in
    # through this one. The refusal costs nothing at render time: it only
    # fires on misuse.
    def _refuse_mutation(self, verb: str) -> NoReturn:
        raise ReactivityError(
            f"``.{verb}()`` on a ClientExpression — an expression is a "
            f"READ, there is no target to assign to. The call would emit "
            f"invalid JS (``{self._expr} = …``), which would only show at "
            f"browser bind time.\n"
            f"  Call the mutator on the FIELD: ``state.field.{verb}(…)``."
        )

    def toggle(self, item: Any = _NO_ITEM) -> NoReturn:
        self._refuse_mutation("toggle")

    def increment(self, by: float = 1) -> NoReturn:
        self._refuse_mutation("increment")

    def decrement(self, by: float = 1) -> NoReturn:
        self._refuse_mutation("decrement")

    def set(self, value: Any) -> NoReturn:
        self._refuse_mutation("set")

    def append(self, item: Any) -> NoReturn:
        self._refuse_mutation("append")

    def remove(self, item: Any) -> NoReturn:
        self._refuse_mutation("remove")

    def clear(self) -> NoReturn:
        self._refuse_mutation("clear")

    def __repr__(self) -> str:
        return f"ClientExpression({self._expr!r})"


def _logical(left: ClientBinding, operator: str, helper: str, other: Any) -> ClientExpression:
    """``left and other`` / ``left or other``: JS's ``&&`` / ``||`` on a
    scalar ``left``, ``$bz.py.and_`` / ``or_`` otherwise."""
    path, right = left.binding_path(), _to_js(other)
    scalar = left.scalar and _plain(other)
    if left.scalar:
        return ClientExpression(f"({path} {operator} {right})", scalar=scalar)
    return ClientExpression(f"$bz.py.{helper}({path}, {right})", scalar=scalar)


# ───────────────────────────────────────────────────────────────────────────
# ClientState
# ───────────────────────────────────────────────────────────────────────────


#: What a ``ClientState`` key may be: a JS name, since it is one in
#: ``$bz.state.<Class>.<key>.<field>``.
_CLIENT_KEY: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class ClientState(State):
    """Typed state mirrored into the browser by the runtime."""

    __persist__: ClassVar[ClientPersist] = "memory"
    __send_to_server__: ClassVar[bool] = True

    def __init_subclass__(
        cls,
        *,
        persist: ClientPersist | None = None,
        send_to_server: bool | None = None,
        **kwargs: object,
    ) -> None:
        super().__init_subclass__(**kwargs)

        if persist is not None:
            if persist not in PERSISTS:
                raise ValueError(
                    f"Invalid persist {persist!r} on {cls.__name__} : "
                    f"expected one of {PERSISTS}."
                )
            cls.__persist__ = persist

        if send_to_server is not None:
            # ``isinstance`` rather than a truth test: ``send_to_server=""``
            # or ``="false"`` are the plausible typos, and the second is
            # TRUTHY — it would do the exact opposite of what it reads,
            # with nothing reported. The one setting whose wrong value is
            # mute deserves its guard.
            if not isinstance(send_to_server, bool):
                raise ValueError(
                    f"Invalid send_to_server {send_to_server!r} on "
                    f"{cls.__name__} : expected True or False."
                )
            cls.__send_to_server__ = send_to_server

    def __init__(self, *, key: str = "default") -> None:
        # ⚠️ The key is pasted into the browser's code: every binding of
        # this instance reads ``$bz.state.<Class>.<key>.<field>``. A key
        # that is not a JS name breaks that path (``task-12``, ``12``); one
        # made from a user's words would run them — ``Notes(key=folder)``
        # with a folder named ``a,alert(1),$el``.
        if not isinstance(key, str) or not _CLIENT_KEY.fullmatch(key):
            raise ValueError(
                f"{type(self).__name__}(key={key!r}): a ClientState key is a "
                "name — letters, digits and ``_``, not starting with a digit — "
                "because it is written into the browser's code. Build it from "
                "an id (``f\"task_{task_id}\"``), never from text."
            )
        super().__init__(key=key)

    # ── Render-flag-aware attribute access ─────────────────────────────

    def __getattribute__(self, name: str) -> Any:
        # Dunder / private attributes always pass through unchanged. This
        # also short-circuits ``self._key`` etc. used internally by the
        # binding constructor below.
        if name.startswith("_"):
            return object.__getattribute__(self, name)

        # When NOT rendering, behave like a regular State — handlers see
        # raw Python values.
        if not _RENDERING.get():
            return object.__getattribute__(self, name)

        # Inside a render : only Field accesses get wrapped. Methods,
        # computed properties, validators stay normal.
        descriptor = inspect.getattr_static(type(self), name, None)
        if not isinstance(descriptor, Field):
            return object.__getattribute__(self, name)

        # Resolve the raw value via the descriptor with rendering OFF, so
        # we don't recurse forever when ``Field.__get__`` reads internal
        # state (and so factory defaults still get cached on the instance).
        token = _RENDERING.set(False)
        try:
            raw_value = object.__getattribute__(self, name)
        finally:
            _RENDERING.reset(token)

        return ClientBinding(
            class_name=type(self).__name__,
            instance_key=object.__getattribute__(self, "_key"),
            field_name=name,
            value=raw_value,
            sends_to_server=type(self).__send_to_server__,
            scalar=None if descriptor.type_ is None else holds_scalars(descriptor.type_),
        )
