"""``Field`` descriptor — the storage / access primitive for typed state.

Every typed attribute on a :class:`~bretzel.state.base.State` subclass is
backed by a :class:`Field` instance. The descriptor's two jobs :

1. Read / write the value on the host instance, with no extra ceremony at
   the call site (``cart.coupon`` reads, ``cart.coupon = "X"`` writes).
2. Hook the framework's :class:`~bretzel.core.tracking.DependencyTracker`
   into every read and write, so ``@computed`` / re-render observers see
   the right dependency graph.

The metaclass in :mod:`bretzel.state.base` is responsible for detecting
plain class-level annotations and wrapping them in ``Field`` automatically.
Users only need :func:`field` for non-trivial defaults (``default_factory``
mainly).
"""

from __future__ import annotations

import functools
import math
import types
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Final, Union, get_args, get_origin

from bretzel.core.client_json import loads_client_json
from bretzel.core.tracking import TRACKER
from bretzel.state.types import decode_value

# ───────────────────────────────────────────────────────────────────────────
# Sentinel — distinguishable from any real ``default`` (including ``None``)
# ───────────────────────────────────────────────────────────────────────────


class _Missing:
    __slots__ = ()

    def __repr__(self) -> str:
        return "MISSING"


MISSING: Final[Any] = _Missing()


# ───────────────────────────────────────────────────────────────────────────
# Where a field is read from
# ───────────────────────────────────────────────────────────────────────────

#: A page or a zone is being drawn: the scopes answer with bindings and
#: stamped values instead of raw ones (``scopes/client.rendering_scope``).
_RENDERING: ContextVar[bool] = ContextVar("bretzel_client_rendering", default=False)

#: A write is being checked: it may still be rolled back.
_CHECKING: ContextVar[bool] = ContextVar("bretzel_field_checking", default=False)


@contextmanager
def _checking() -> Iterator[None]:
    """Written, not accepted yet. No change is announced before the
    validators agree, so a ``@computed`` they read is computed afresh, and
    not kept."""
    token = _CHECKING.set(True)
    try:
        yield
    finally:
        _CHECKING.reset(token)


# ───────────────────────────────────────────────────────────────────────────
# Form-data coercion
# ───────────────────────────────────────────────────────────────────────────

# Strings the dispatcher + plain HTML forms can plausibly send for a
# bool field. Anything outside this set raises so we don't silently
# turn "maybe" into True/False.
_TRUE_STRINGS = frozenset({"true", "1", "on", "yes"})
_FALSE_STRINGS = frozenset({"false", "0", "off", "no", ""})
_BOOL_STRINGS_HINT = repr(sorted(_TRUE_STRINGS | _FALSE_STRINGS))

_SCALAR_TYPES: Final[tuple[type, ...]] = (bool, int, float)

#: The declared types with NOTHING to decode — no business codec, no
#: enumeration. They cover nearly every field, hence the fast exit in
#: :meth:`Field.__set__`.
_NOTHING_TO_DECODE: Final[frozenset[Any]] = frozenset(
    {str, int, float, bool, None}
)

#: The containers a field may declare and a control serialises to JSON.
#: ``tuple`` is NOT there: ``json.loads`` never produces a tuple, so
#: announcing it would make everything coming from the form raise.
_COMPOSITE_TYPES: Final[tuple[type, ...]] = (list, dict)

#: The ways two concurrent writes combine. ``None`` — absent from here —
#: means "replace", and that is the default: for a CHOICE (a page, a
#: sort), the last writer is right.
MERGES: Final[tuple[str, ...]] = ("add",)


def _resolve_scalar_target(type_: Any) -> type | None:
    """Return the scalar type to coerce *into*, or ``None`` if N/A.

    Only two annotation shapes coerce :

    - Plain scalar : ``flag: bool`` → ``bool``.
    - Nullable scalar : ``flag: bool | None`` / ``Optional[bool]`` →
      ``bool``. We unwrap only when ``None`` is the *only* extra arg so
      ambiguous unions like ``int | str`` stay untouched (the form
      string is a legitimate value for the ``str`` branch).
    """
    if type_ in _SCALAR_TYPES:
        return type_  # type: ignore[no-any-return]
    origin = get_origin(type_)
    if origin is Union or origin is types.UnionType:
        args = get_args(type_)
        non_none = [a for a in args if a is not type(None)]
        if len(non_none) == 1 and non_none[0] in _SCALAR_TYPES:
            return non_none[0]  # type: ignore[no-any-return]
    return None


class _SkipAssignment:
    """Sentinel returned by :func:`_coerce_scalar` to tell
    :meth:`Field.__set__` to no-op on this write. Used when a form
    sends an empty string for a typed-non-str field — semantically,
    "the user didn't enter a value", which should leave the current
    state field untouched rather than blowing up with a coercion
    error or silently storing garbage."""


_SKIP_ASSIGNMENT: _SkipAssignment = _SkipAssignment()


def _resolve_container_target(type_: Any) -> type | None:
    """``list`` / ``dict``, including PARAMETERISED and nullable. Else ``None``.

    ``list[str]`` is not ``list``: ``type_ in (list, dict)`` is false, and
    yet it is the most common annotation — the one ``state.md`` gives as
    an example (``tags: list[str] = field(default_factory=list)``).
    Without this resolution, decoding only applied to bare annotations and
    let through the form everyone writes. Found while re-reading the fix,
    not while writing it.

    Same caution as :func:`_resolve_scalar_target` about unions: we only
    unwrap when ``None`` is the single other member.
    """
    if type_ in _COMPOSITE_TYPES:
        return type_  # type: ignore[no-any-return]
    origin = get_origin(type_)
    if origin in _COMPOSITE_TYPES:
        return origin  # type: ignore[no-any-return]
    if origin is Union or origin is types.UnionType:
        non_none = [a for a in get_args(type_) if a is not type(None)]
        if len(non_none) == 1:
            return _resolve_container_target(non_none[0])
    return None


def _coerce_composite(value: Any, type_: Any) -> Any:
    """Decode the JSON a COMPOSITE-valued control drops in the form.

    Six components carry a value that is not a scalar — a multiple
    selection (``toggle_group`` / ``select`` / ``combobox``), two bounds
    (``date_range_picker``, ``slider(range=True)``), a split
    (``resizable``). No `<input>` carries anything but a string, so they
    all serialise with ``JSON.stringify`` into a hidden field.

    Without this decoding, a ``list`` field would receive the STRING
    ``'["a","b"]'`` and store it as-is. The next render would do
    ``list(...)`` on it and display its characters; the mush would be
    re-posted, and it would **survive the reload**. No error anywhere —
    exactly the failure mode scalar coercion exists to remove on
    ``bool``/``int``, applied one notch higher.

    Rules:

    - empty string → empty container. "Nothing selected" is a value the
      user chose, not an absence of input — skipping it (as ``""`` does on
      an ``int``) would make a multi-select impossible to EMPTY, the exact
      twin of the unticked-checkbox bug;
    - a string that **looks like** a container (``[…]`` / ``{…}``) is
      decoded, and malformed JSON raises ``ValueError`` there — so a field
      message, not a silence;
    - **everything else passes THROUGH**, and this clause is the most
      important of the three. The ``ClientState`` store does not travel as
      JSON: htmx serialises an array **element by element**
      (``formDataFromObject``: ``obj[key].forEach(v => append(key, v))``),
      so a ``list`` field of a ``ClientState`` receives ``"change"``, not
      ``'["change"]'``. A first version of this decoding raised on that,
      and since ``State._apply_fields`` has no guard, **every action on a
      page carrying such a state returned 500**. Six playground states
      were affected, and the full suite was green: no gate posts a client
      store. Found by re-reading, not by a test.

    A ``list`` takes every value sent under its name
    (:func:`~bretzel.state._wire_name.every_value`), so it arrives here as
    a list, or as the lone string of a name sent once: that string is the
    list's one element. Its items are read in the declared item type —
    ``list[int]`` gets ints, as a scalar ``int`` field does.
    """
    container = _resolve_container_target(type_)
    if container is None or not isinstance(value, (str, list)):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return container()
        if text.startswith(("[", "{")):
            value = _decode_container(value, text, container)
        elif container is not list:
            return value  # not a serialised container — clause 3
        else:
            value = [value]
    return _coerce_items(value, type_) if container is list else value


def wants_every(type_: Any) -> bool:
    """Whether a reader of ``type_`` takes every value of a repeated name."""
    return _resolve_container_target(type_) is list


def _coerce_items(values: list[Any], type_: Any) -> list[Any]:
    """``values`` in the scalar item type of ``list[...]`` (``Optional``
    unwrapped) — a business type (``list[date]``) is ``decode_value``'s,
    after. An empty item of a typed list is no item, as an empty ``int``
    field is no value."""
    if get_origin(type_) in (Union, types.UnionType):
        others = [a for a in get_args(type_) if a is not type(None)]
        type_ = others[0] if len(others) == 1 else type_
    args = get_args(type_)
    if not args:
        return list(values)
    coerced = (_coerce_scalar(v, args[0]) for v in values)
    return [v for v in coerced if not isinstance(v, _SkipAssignment)]


def _decode_container(value: str, text: str, type_: type) -> Any:
    """The JSON a composite control serialised, as ``type_``."""
    try:
        decoded = loads_client_json(text)
    except ValueError as exc:
        raise ValueError(
            f"Cannot read {value!r} as JSON for a field "
            f"{type_.__name__} : {exc}."
        ) from exc
    if not isinstance(decoded, type_):
        raise ValueError(
            f"{value!r} decodes to {type(decoded).__name__}, not to "
            f"{type_.__name__}."
        )
    return decoded


def _coerce_scalar(value: Any, type_: Any) -> Any:
    """Coerce string form-data values to a field's declared scalar type.

    Form submissions arrive as strings ; without this, handlers would
    need per-field ``if value in ("true", "false")`` ladders before
    ``setattr(state, key, value)``. Only ``str → bool|int|float`` is
    performed — non-string values and non-scalar fields pass through.

    Empty string for a typed (non-str) field returns the
    :data:`_SKIP_ASSIGNMENT` sentinel : an HTML form sends ``""`` for
    an unfilled ``type="number"`` input (or similar), which the
    handler should treat as "no value provided" rather than a
    coercion error. The descriptor catches the sentinel and skips
    the assignment, leaving the field at its current value.

    Raises :class:`ValueError` on malformed *non-empty* input so bad
    data still surfaces loudly instead of landing a nonsensical
    value in state.
    """
    if not isinstance(value, str) or type_ is None:
        return value
    target = _resolve_scalar_target(type_)
    # ``int`` / ``float`` fields : empty form value (typical HTML
    # ``type="number"`` input erased by the user) → tell the
    # descriptor to skip the assignment. Without this the dispatch
    # would 500 on ``float("")`` / ``int("")``. ``str`` and ``bool``
    # keep their existing handling : "" is a valid str, and bool's
    # legacy ``_FALSE_STRINGS`` includes "" → False.
    if value == "" and target in (int, float):
        return _SKIP_ASSIGNMENT
    if target is bool:
        v = value.strip().lower()
        if v in _TRUE_STRINGS:
            return True
        if v in _FALSE_STRINGS:
            return False
        raise ValueError(
            f"Cannot coerce {value!r} to bool — expected one of "
            f"{_BOOL_STRINGS_HINT}."
        )
    if target is int:
        return int(value)  # int() already strips whitespace ; ValueError on garbage
    if target is float:
        number = float(value)
        if not math.isfinite(number):
            # ``float()`` reads "nan", "inf", "1e999": none is a value a
            # person types, and none can go back to the browser as JSON.
            raise ValueError(f"{value!r} is not a finite number.")
        return number
    return value


@functools.cache
def _none_reads_empty(type_: Any) -> bool:
    """Whether ``""`` means ``None`` to ``type_``: an ``Optional`` of
    something ``""`` is not already a value of (text, a container)."""
    if get_origin(type_) not in (Union, types.UnionType):
        return False
    others = [a for a in get_args(type_) if a is not type(None)]
    return (len(others) < len(get_args(type_)) and str not in others
            and Any not in others and _resolve_container_target(type_) is None)


def _coerce_to(value: Any, type_: Any) -> Any:
    """A form value in its declared type: scalar, then container, then
    business type (a ``date`` arrives as ``"2026-03-04"``).

    Fast exit on ``decode_value``: nearly every type is ``str``/``int``/
    ``bool``, and the call would do nothing for them on every field write.
    """
    # An empty control on an ``X | None`` field says None: the declaration
    # makes "no value" a value. A ``str | None`` keeps the text it was sent.
    if value == "" and isinstance(value, str) and _none_reads_empty(type_):
        return None
    value = _coerce_scalar(value, type_)
    if isinstance(value, _SkipAssignment):
        return value
    value = _coerce_composite(value, type_)
    if type_ not in _NOTHING_TO_DECODE:
        try:
            value = decode_value(type_, value)
        except (TypeError, ArithmeticError, AttributeError) as exc:
            # The decoders refuse in their own words: ``Decimal("12,50")``
            # raises ``InvalidOperation``, ``date.fromisoformat(3)`` a
            # ``TypeError``, ``UUID(42)`` an ``AttributeError``. A refusal
            # of the value is a ``ValueError`` here — the one a form field,
            # a stored row and a client payload all turn into « the default
            # stays »; any other escaped as a 500 on every request.
            raise ValueError(f"{value!r} is not a {getattr(type_, '__name__', type_)}: "
                             f"{exc}") from exc
    return value


def coerce_form_value(value: Any, type_: Any) -> tuple[bool, Any]:
    """``(provided, value)`` — a submitted string in the declared type.

    The path a HANDLER PARAMETER takes (``def reached(step: int)``), the
    same as a state field's, so ``step`` is an ``int`` there too: it used
    to receive the raw ``"3"``, and ``step > 2`` raised a 500. ``provided``
    is ``False`` for an empty value on a typed field — "the user entered
    nothing", not a coercion error. Raises ``ValueError`` on garbage.
    """
    value = _coerce_to(value, type_)
    if isinstance(value, _SkipAssignment):
        return False, None
    return True, value


#: The key under which :func:`assign_fields` parks the writes of a batch.
_BATCH_KEY = "_bz_batch"


def assign_fields(instance: Any, values: dict[str, Any]) -> tuple[dict[str, str], set[str]]:
    """Write several fields as ONE mutation. ``(errors, rejected)``.

    A submitted form is one gesture: its whole-instance validators must
    see it WHOLE. Assigned one field at a time, "passwords match" compared
    the new password with the PREVIOUS confirmation, rejected it, rolled
    it back — and then compared the new confirmation with the old
    password, so two identical passwords were reported different.

    Each field still runs its coercion and its single-field validators on
    assignment; a refusal there lands in ``errors[field]`` and leaves the
    field as it was. The whole-instance validators run once, after the
    last field. If one refuses, EVERY field the batch wrote is restored
    and its message goes to ``errors["_"]`` (the form's own message).
    ``rejected`` names the submitted fields whose value was not kept, so
    the caller can show the user's input back.
    """
    errors: dict[str, str] = {}
    rejected: set[str] = set()
    written: list[tuple[Field, bool, Any]] = []
    instance.__dict__[_BATCH_KEY] = written
    try:
        with _checking():
            for name, value in values.items():
                try:
                    setattr(instance, name, value)
                except ValueError as exc:
                    errors[name] = str(exc)
                    rejected.add(name)
    finally:
        del instance.__dict__[_BATCH_KEY]
    validators_map: dict[str | None, list[Any]] = getattr(
        type(instance), "__validators__", {})
    try:
        with _checking():
            for v in validators_map.get(None, ()):
                v.fn(instance)
    except Exception as exc:
        for fld, had_previous, previous in reversed(written):
            if had_previous:
                instance.__dict__[fld._storage_key] = previous
            else:
                instance.__dict__.pop(fld._storage_key, None)
        if not isinstance(exc, ValueError):
            raise
        errors["_"] = str(exc)
        rejected.update(values)
        return errors, rejected
    for fld, _had_previous, _previous in written:
        TRACKER.notify_change(instance, fld.name)
    return errors, rejected


# ───────────────────────────────────────────────────────────────────────────
# Descriptor
# ───────────────────────────────────────────────────────────────────────────


class Field:
    """Per-attribute descriptor.

    Instances are configured with a default (value or factory) and an
    optional ``type_`` annotation captured at class-build time. The actual
    name is filled in by :py:meth:`__set_name__` when the descriptor is
    assigned to a class attribute.

    Storage layout : the value is kept on the host instance under the
    private key ``f"_field_{name}"``. We avoid name mangling and never
    shadow the public attribute (which is the descriptor itself).
    """

    __slots__ = (
        "_storage_key", "default", "default_factory", "merge", "name",
        "type_", "url",
    )

    def __init__(
        self,
        *,
        default: Any = MISSING,
        default_factory: Callable[[], Any] | None = None,
        type_: type | None = None,
        url: str | None = None,
        merge: str | None = None,
    ) -> None:
        if default is not MISSING and default_factory is not None:
            raise ValueError(
                "Field cannot have both a 'default' and a 'default_factory'."
            )
        self.default = default
        self.default_factory = default_factory
        self.type_: type | None = type_
        #: The name this field carries in the URL — ``field(url="sort")``.
        #: It DECLARES the name; it is not enough to make the field
        #: addressable (``addressable=True`` on the class is what lights
        #: it up), because what is in a URL is PUBLIC and must never be
        #: obtained by accident. Cf. :mod:`bretzel.state.url`.
        self.url: str | None = url
        #: How two concurrent writes combine. ``None`` replaces — the
        #: last writer wins. ``"add"`` sums: the commit sends the DELTA,
        #: and the store applies it without reading, so two concurrent
        #: requests both count.
        self.merge: str | None = merge
        self.name: str = ""  # populated by __set_name__
        self._storage_key: str = ""

    # ── Descriptor protocol ─────────────────────────────────────────────

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name
        self._storage_key = f"_field_{name}"

    def __get__(self, instance: object | None, owner: type | None = None) -> Any:
        if instance is None:
            return self  # class-level access returns the descriptor itself
        TRACKER.track_access(instance, self.name)
        try:
            value = instance.__dict__[self._storage_key]
        except KeyError:
            value = self._resolve_default(instance)
        if type(value).__hash__ is None:  # a list, a dict, a set
            TRACKER.note_in_place()
        return value

    def __set__(self, instance: object, value: Any) -> None:
        cls = type(instance)
        validators_map: dict[str | None, list[Any]] = getattr(cls, "__validators__", {})

        # Form-data strings become the declared type before anything else
        # sees them — the same pipeline a handler parameter goes through.
        value = _coerce_to(value, self.type_)

        # ``_SKIP_ASSIGNMENT`` sentinel : the coercer detected an
        # empty form-data value targeting a typed-non-str field
        # (e.g. ``type="number"`` input erased by the user). Skip
        # the write entirely so the current value is preserved and
        # no validator runs on a placeholder. This is what every
        # form handler ``server_changed(**kwargs)`` expects when
        # a numeric input is emptied — without this, the dispatch
        # would 500 on a ``float("")`` ValueError.
        if isinstance(value, _SkipAssignment):
            return

        # 1. Single-field validators in declaration order. Each may transform
        #    or reject ; the chained return value is what gets stored.
        for v in validators_map.get(self.name, ()):
            value = v.fn(instance, value)

        # 2. Capture previous state for rollback if a whole-instance
        #    validator rejects after we've written.
        had_previous = self._storage_key in instance.__dict__
        previous: Any = instance.__dict__.get(self._storage_key)

        instance.__dict__[self._storage_key] = value
        if hasattr(instance, "_dirty"):
            instance._dirty = True  # type: ignore[attr-defined]

        # Inside :func:`assign_fields`, the whole-instance validators and
        # the change signal wait for the LAST field of the batch.
        batch = instance.__dict__.get(_BATCH_KEY)
        if batch is not None:
            batch.append((self, had_previous, previous))
            return

        # 3. Whole-instance validators (multi-field invariants).
        try:
            with _checking():
                for v in validators_map.get(None, ()):
                    v.fn(instance)
        except Exception:
            # Rollback — restore prior storage exactly as it was.
            if had_previous:
                instance.__dict__[self._storage_key] = previous
            else:
                instance.__dict__.pop(self._storage_key, None)
            raise

        # 4. Notify only after the mutation has been validated end-to-end.
        TRACKER.notify_change(instance, self.name)

    # ── Helpers ─────────────────────────────────────────────────────────

    def _resolve_default(self, instance: object) -> Any:
        """Return the field's default for ``instance``.

        With ``default_factory`` we materialise the value once and cache
        it on the instance, so each instance gets its own object — the
        mutable-default trap that plain Python defaults are subject to.
        """
        if self.default_factory is not None:
            value = self.default_factory()
            instance.__dict__[self._storage_key] = value
            return value
        if self.default is not MISSING:
            return self.default
        raise AttributeError(
            f"Field {self.name!r} has no value and no default."
        )

    def has_value(self, instance: object) -> bool:
        """``True`` iff ``instance`` has an explicitly stored value for this
        field (defaults aren't materialised by this check). A read of the
        field, for whoever is tracking."""
        TRACKER.track_access(instance, self.name)
        return self._storage_key in instance.__dict__

    def __repr__(self) -> str:
        parts = [f"name={self.name!r}"]
        if self.default is not MISSING:
            parts.append(f"default={self.default!r}")
        if self.default_factory is not None:
            parts.append(f"default_factory={self.default_factory!r}")
        if self.type_ is not None:
            parts.append(f"type_={self.type_!r}")
        return f"Field({', '.join(parts)})"


# ───────────────────────────────────────────────────────────────────────────
# Public sugar
# ───────────────────────────────────────────────────────────────────────────


def field(
    *,
    default: Any = MISSING,
    default_factory: Callable[[], Any] | None = None,
    url: str | None = None,
    merge: str | None = None,
) -> Any:
    """Declare a typed state field."""
    if isinstance(default, list | dict | set):
        # The guard lives here because every declaration goes through
        # ``field()``. Without it ``field(default=[])`` would pass — the
        # literal is then SHARED by every instance, and mutating one
        # mutates the others.
        raise ValueError(
            f"field(default={default!r}): a mutable literal would be "
            f"shared by every instance of the state. Write "
            f"`field(default_factory={type(default).__name__})`, which "
            f"builds one per instance."
        )
    if default is not MISSING and default_factory is not None:
        raise ValueError(
            "field() takes `default` OR `default_factory`, not both."
        )
    if merge is not None and merge not in MERGES:
        raise ValueError(
            f"field(merge={merge!r}): accepted values {MERGES}, or "
            f"``None`` to replace (the default)."
        )
    return Field(
        default=default,
        default_factory=default_factory,
        url=url,
        merge=merge,
    )
