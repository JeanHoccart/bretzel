"""``AnyWidget`` — a widget written in JavaScript: Bretzel hosts AFM modules.

::

    from bretzel import AnyWidget

    class Sheet(AnyWidget):
        _esm = "sheet.js"          # beside this Python file
        _css = "sheet.css"         # optional
        pages: str                 # the traits, typed like a state's fields
        items: list = []
        tool: str = "pen"
        page: int = 1

    sheet = Sheet(pages=url, items=ink, tool=pens.tool, page=reader.page,
                  on_message=sheet_ops, classes="w-full h-full")
    ui.icon_button("undo", on_click=sheet.send({"op": "undo"}))

The module is an anywidget Front-End Module (https://anywidget.dev/en/afm/),
the standard Jupyter, marimo and Panel host::

    export default {
      initialize({ model, signal }) { … },          // once per model
      render({ model, el, signal }) { … },          // once per element
    };

``model.get/set/save_changes``, ``model.on("change:x")``,
``model.on("msg:custom")``, ``model.off``, ``model.send(content)``. The
factory form, ``export default async () => ({ … })``, is called once per
model before ``initialize``.

A trait receives a JSON value, a server state field or a ``ClientState``
field:

- a **value** is sent with the element; a redraw that changes it fires
  ``change:x``;
- a **server state field** (``reader.page``) is sent the same way, and
  ``model.set("page", 3); model.save_changes()`` writes it into the state
  (:func:`~bretzel.state.submission.keep_sent_traits`, its fields signed
  at render): the zones that read it redraw, this one included, and the
  module hears ``change:page`` only if the value differs from its own. A
  field holding a ``dict`` or ``None`` carries no trace of where it was
  read, so it is sent as a value;
- a **ClientState field** (``pens.tool``) is followed in the browser:
  ``change:tool`` when anything writes it, and ``save_changes()`` writes
  it.

``on_message=handler``: ``model.send(content)`` calls ``handler(content)``
on the server, once per message, in order. What the module sends while a
request is in flight leaves in one batch and makes one redraw.
``.send(content)`` is a client action (no round trip) that fires
``msg:custom`` in the module.

The server never touches the element's children: a morph syncs the
attributes it rendered and stops there (:data:`DATA_BZ_OWN_CHILDREN`).
``signal`` aborts when the element leaves the page or is replaced; the
model, and its ``initialize`` signal, live while one of its elements does.

The module and its stylesheet are served by the app
(:data:`~bretzel.runtime.protocol.ROUTE_MODULE`), and so are the files they
import relatively. A library import (``import * as L from "leaflet"``)
resolves through the page's import map, from the app's ``vendor/``
(:mod:`bretzel.render.libraries`); the element links the library's
stylesheets before its own. A library the app has not vendored is refused
at render, with the command that brings it.
"""

from __future__ import annotations

import copy
import functools
import inspect
import json
import sys
import types
import typing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Final, Literal, get_args, get_origin

from bretzel.components.base import Component
from bretzel.components.base.attrs import ComponentDefinitionError, ComponentUsageError
from bretzel.components.base.events import refuse_raw_script
from bretzel.components.base.metaclass import RESERVED_KWARGS
from bretzel.components.meta.anywidget.module import libraries_of
from bretzel.components.meta.anywidget.theme import ANYWIDGET_THEME
from bretzel.core.base_path import with_base
from bretzel.core.tree import Element
from bretzel.render.context import current_context
from bretzel.render.libraries import install_command, missing_libraries
from bretzel.runtime.protocol import (
    DATA_BZ_OWN_CHILDREN,
    MODULE_SUFFIXES,
    ROUTE_ACTION,
    ROUTE_MODULE,
)
from bretzel.state.scopes.client import ClientAction, ClientBinding, ClientExpression
from bretzel.state.scopes.server import ServerState
from bretzel.state.submission import keep_sent_traits, state_path

#: The DOM command ``.send(content)`` dispatches on the element; the
#: runtime turns it into ``msg:custom``.
MESSAGE_COMMAND: Final[str] = "bz-message"

#: Names a trait cannot take: the call's own words.
_TAKEN: Final[frozenset[str]] = frozenset({*RESERVED_KWARGS, "send", "on_message"})

_MISSING: Final = object()


@dataclass(frozen=True)
class Trait:
    """A trait as the class declares it."""

    name: str
    type: Any
    default: Any = _MISSING

    @property
    def required(self) -> bool:
        return self.default is _MISSING

    @property
    def type_name(self) -> str:
        tp = self.type
        if isinstance(tp, type) and get_origin(tp) is None:
            return tp.__name__
        return str(tp).replace("typing.", "")


class AnyWidget(Component):
    """A component written in JavaScript, in a module next to your Python file.

    Subclass it; the annotations are the traits::

        class Counter(AnyWidget):
            _esm = "counter.js"      # beside this file; _css optional
            count: int = 0

        Counter(count=state.count, on_message=handle)   # a value, a server
        # field (save_changes() writes it) or a ClientState field
        ui.button("Reset", on_click=counter.send({"op": "reset"}))

    The module (anywidget.dev/en/afm)::

        export default { render({ model, el, signal }) {
          model.get("count"); model.on("change:count", draw);
          model.on("msg:custom", (msg) => …);
          model.set("count", 3); model.save_changes();
          model.send({ op: "x" });     // → handle(content) on the server
        } };

    ``bretzel describe module:Counter`` lists a widget's traits and what
    its module listens to.

    Args:
        on_message: The Python function the server calls with each
            message the JavaScript module sends with
            ``model.send(content)``, once per message, in order.
    """

    THEME: ClassVar[dict[str, Any]] = ANYWIDGET_THEME
    THEME_KEY: ClassVar[str] = "anywidget"
    DEFAULT_TAG: ClassVar[str] = "bz-widget"
    IS_CONTAINER: ClassVar[bool] = False
    EVENTS: ClassVar[tuple[str, ...]] = ("message",)
    IMPERATIVE: ClassVar[tuple[str, ...]] = ("send",)

    #: The module, a path relative to the class's Python file.
    _esm: ClassVar[str] = ""
    #: Its stylesheet, optional, same rule.
    _css: ClassVar[str] = ""

    #: Derived at class creation: the traits, and where the files are.
    __traits__: ClassVar[dict[str, Trait]] = {}
    __bz_module_dir__: ClassVar[Path | None] = None
    __bz_esm__: ClassVar[Path | None] = None
    __bz_css__: ClassVar[Path | None] = None
    #: The libraries the module imports (``"leaflet"``), read once.
    __bz_libraries__: ClassVar[tuple[str, ...]] = ()

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.__traits__ = _collect_traits(cls)
        cls.BINDABLE_PROPS = tuple(cls.__traits__)
        cls.__bz_module_dir__, cls.__bz_esm__, cls.__bz_css__ = _assets(cls)
        cls.__bz_libraries__ = libraries_of(cls.__bz_esm__, cls.__bz_module_dir__)

    def __init__(self, *, on_message: Any = None, **kwargs: Any) -> None:
        cls = type(self)
        if cls is AnyWidget:
            raise ComponentUsageError(
                "AnyWidget is subclassed, not called: `class Sheet(AnyWidget): "
                "_esm = \"sheet.js\"; page: int = 1`, then `Sheet(page=…)`."
            )
        if "<locals>" in cls.__qualname__:
            raise ComponentUsageError(
                f"{cls.__name__} is defined inside a function: the page finds "
                f"its module by the class's importable name. Define it at "
                f"module level."
            )
        values: dict[str, Any] = {}
        sources: dict[str, Any] = {}
        for name, trait in cls.__traits__.items():
            if name in kwargs:
                raw = kwargs.pop(name)
            elif not trait.required:
                raw = copy.deepcopy(trait.default)
            else:
                raise ComponentUsageError(
                    f"{cls.__name__}({name}=…) is required: the trait "
                    f"`{name}: {trait.type_name}` has no default."
                )
            values[name], sources[name] = _take(cls, trait, raw)
        stray = [k for k in kwargs if k not in RESERVED_KWARGS]
        if stray:
            raise ComponentUsageError(
                f"{cls.__name__}({stray[0]}=…): {cls.__name__} has no trait "
                f"{stray[0]!r}. Its traits: {', '.join(cls.__traits__) or '(none)'}. "
                f"A new one is an annotation on the class "
                f"(`{stray[0]}: int = 0`)."
            )
        _check_message_handler(cls, on_message)
        super().__init__(**kwargs)
        self._values = values
        self._client_paths = {
            name: source.serialize_path()
            for name, source in sources.items() if isinstance(source, ClientBinding)
        }
        ctx = current_context()
        server = {name: source for name, source in sources.items() if isinstance(source, list)}
        self._save_action = (
            _action(ctx, functools.partial(keep_sent_traits, bz_traits=server), self.id, "save")
            if server else None
        )
        self._message_action = (
            _action(ctx, on_message, self.id, "message", messages=True)
            if on_message is not None else None
        )

    # ── The imperative surface ─────────────────────────────────────────

    def send(self, content: Any) -> ClientAction:
        """A client action: the module hears ``msg:custom`` with ``content``
        — a JSON value, or a client field read when the action runs."""
        try:
            return self._dispatch_command(MESSAGE_COMMAND, value=content)
        except TypeError as exc:
            raise ComponentUsageError(
                f"{type(self).__name__}.send({content!r}): a message is a JSON "
                f"value — text, number, bool, None, list, dict — or a client "
                f"field. {exc}"
            ) from None

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        cls = type(self)
        attrs = self.emit_attrs()
        attrs["class"] = self.slot_class("root")
        attrs[DATA_BZ_OWN_CHILDREN] = ""
        attrs["data-bz-esm"] = module_url(cls, cls.__bz_esm__)
        sheets = _library_styles(cls)
        if cls.__bz_css__ is not None:
            sheets.append(module_url(cls, cls.__bz_css__))
        if sheets:
            attrs["data-bz-css"] = " ".join(sheets)
        attrs["data-bz-traits"] = _json(self._values)
        if self._client_paths:
            attrs["data-bz-client"] = _json(self._client_paths)
        if self._save_action is not None:
            attrs["data-bz-save"] = _json(self._save_action)
        if self._message_action is not None:
            attrs["data-bz-message"] = _json(self._message_action)
        return Element(tag=self._tag, attrs=attrs, children=())


def _library_styles(cls: type[AnyWidget]) -> list[str]:
    """The stylesheets of the libraries the module imports, from the
    app's ``vendor/``. A library the app does not have is refused here: the
    browser would fail to resolve the import and draw an empty box."""
    if not cls.__bz_libraries__:
        return []
    app = getattr(current_context(), "app", None)
    if not hasattr(app, "libraries"):
        return []  # rendered outside an app: nothing to resolve against
    vendor = app.libraries
    missing = missing_libraries(vendor, cls.__bz_libraries__)
    if missing:  # every one of them when the app has no vendor/
        raise ComponentUsageError(
            f"{cls.__name__}: its module imports {missing[0]!r}, and the app's "
            f"vendor/ does not have it. In the app's folder: "
            f"`{install_command(missing[0])}`."
        )
    return vendor.styles_for(cls.__bz_libraries__) if vendor is not None else []


# ── Class creation ────────────────────────────────────────────────────────


def _collect_traits(cls: type) -> dict[str, Trait]:
    """The annotations the AnyWidget subclasses declare, base first."""
    try:
        hints = typing.get_type_hints(cls)
    except (NameError, TypeError):
        hints = {}
    traits: dict[str, Trait] = {}
    for klass in reversed(cls.__mro__):
        if not (isinstance(klass, type) and issubclass(klass, AnyWidget)) or klass is AnyWidget:
            continue
        for name, raw in inspect.get_annotations(klass).items():
            tp = hints.get(name, raw)
            if name.startswith("_") or get_origin(tp) is ClassVar or (
                    isinstance(tp, str) and tp.startswith(("ClassVar", "typing.ClassVar"))):
                continue
            if name in _TAKEN or name.startswith("on_") or hasattr(Component, name):
                raise ComponentDefinitionError(
                    f"{cls.__name__}.{name}: a trait cannot be named {name!r}, a "
                    f"word the call or the component already uses. Rename it."
                )
            default = klass.__dict__.get(name, _MISSING)
            if default is not _MISSING:
                _json_or_refuse(cls.__name__, name, default, where="its default")
                if not _fits(default, tp):
                    raise ComponentDefinitionError(
                        f"{cls.__name__}.{name}: the default {default!r} is not a "
                        f"{Trait(name, tp).type_name}."
                    )
            traits[name] = Trait(name, Any if isinstance(tp, str) else tp, default)
    return traits


def _folder(klass: type) -> Path:
    module = sys.modules.get(klass.__module__)
    file = getattr(module, "__file__", None)
    if not file:
        raise ComponentDefinitionError(
            f"{klass.__name__}: its module has no file, so `_esm` has nothing "
            f"to be relative to. Define the class in a module file."
        )
    return Path(file).resolve().parent


def _assets(cls: type) -> tuple[Path, Path, Path | None]:
    """``(folder served, module, stylesheet)``, checked at class creation:
    a module that cannot be found fails at import, not in the browser."""
    owner = next((k for k in cls.__mro__ if "_esm" in k.__dict__ and k is not AnyWidget), None)
    esm = getattr(cls, "_esm", "")
    if owner is None or not isinstance(esm, str) or not esm:
        raise ComponentDefinitionError(
            f"{cls.__name__} names no module: write `_esm = "
            f"\"{cls.__name__.lower()}.js\"`, an ES module beside its Python "
            f"file that exports `{{ render({{ model, el }}) {{ … }} }}`."
        )
    folder = _folder(owner)
    module = _file(cls, "_esm", folder / esm, folder)
    css_owner = next((k for k in cls.__mro__ if "_css" in k.__dict__ and k is not AnyWidget), None)
    css = getattr(cls, "_css", "")
    sheet = None
    if css_owner is not None and css:
        if not isinstance(css, str):
            raise ComponentDefinitionError(f"{cls.__name__}._css is a path, as text.")
        sheet = _file(cls, "_css", _folder(css_owner) / css, folder)
    return folder, module, sheet


def _file(cls: type, attr: str, path: Path, folder: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(folder):
        raise ComponentDefinitionError(
            f"{cls.__name__}.{attr} = {path.name!r} lies outside {folder}: the "
            f"app serves the folder of the class's Python file and below."
        )
    if resolved.suffix not in MODULE_SUFFIXES:
        raise ComponentDefinitionError(
            f"{cls.__name__}.{attr}: {resolved.name} is not a .js, .mjs or .css file."
        )
    if not resolved.is_file():
        raise ComponentDefinitionError(
            f"{cls.__name__}.{attr}: {resolved} does not exist — the path is "
            f"relative to the class's Python file."
        )
    return resolved


# ── Construction ──────────────────────────────────────────────────────────


def _take(cls: type, trait: Trait, raw: Any) -> tuple[Any, Any]:
    """``(value sent, source)`` — the source is the binding of a client
    field, ``[state path, key, field]`` for a server field (what
    ``keep_sent_traits`` writes), ``None`` else."""
    where = f"{cls.__name__}({trait.name}=…)"
    if isinstance(raw, ClientExpression):
        raise ComponentUsageError(
            f"{where} received a computed client expression: a trait is "
            f"written back by `save_changes()`, so it takes the FIELD "
            f"(`{trait.name}=state.{trait.name}`); compute in the module."
        )
    source: Any = None
    value = raw
    if isinstance(raw, ClientBinding):
        source, value = raw, raw.value
    else:
        owner = getattr(raw, "owner", None)
        field_name = getattr(raw, "field_name", None)
        if isinstance(owner, ServerState) and field_name:
            path = state_path(type(owner))
            if path is None:
                raise ComponentUsageError(
                    f"{where}: {type(owner).__name__} is defined inside a "
                    f"function, so the module cannot write it back. Define "
                    f"it at module level."
                )
            source = [path, owner._key, field_name]
    if value is not None or not isinstance(source, ClientBinding):
        # Decoded back: plain JSON data, a stamped ``str`` is a ``str``.
        value = json.loads(_json_or_refuse(cls.__name__, trait.name, value, where="the value"))
        if not _fits(value, trait.type):
            raise ComponentUsageError(
                f"{where}: the trait is `{trait.name}: {trait.type_name}`, and it "
                f"received {type(value).__name__} ({value!r:.60}). Pass a "
                f"{trait.type_name}, or change the annotation."
            )
    return value, source


def _check_message_handler(cls: type, handler: Any) -> None:
    if handler is None:
        return
    refuse_raw_script(cls.__name__, "on_message", handler)
    if not callable(handler):
        raise ComponentUsageError(
            f"{cls.__name__}(on_message=…) takes one Python function, called "
            f"with each message the module sends: `def ops(content): …`."
        )
    try:
        params = inspect.signature(handler).parameters.values()
    except (TypeError, ValueError):
        return
    if not any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
               for p in params):
        raise ComponentUsageError(
            f"{cls.__name__}(on_message=…): the handler receives each message "
            f"as its first argument, and it takes none: `def ops(content): …`."
        )


def _action(ctx: Any, handler: Any, owner_id: str, event: str, *,
            messages: bool = False) -> dict[str, str]:
    """What the runtime posts: the route, the bound arguments, the
    signature and the render's timestamp — set on the element at the post,
    as a toast's button does."""
    action_id, args_blob, sig = ctx.register_action(handler, owner_id, event,
                                                    messages=messages)
    return {"url": with_base(f"{ROUTE_ACTION}/{action_id}"), "args": args_blob,
            "sig": sig, "ts": ctx.render_ts or ""}


# ── Values ────────────────────────────────────────────────────────────────


def _fits(value: Any, tp: Any) -> bool:
    """Whether ``value`` is a ``tp`` — the shapes a JSON trait takes."""
    if tp is Any or tp is object:
        return True
    if tp is None or tp is type(None):
        return value is None
    origin = get_origin(tp)
    if origin is Literal:
        return value in get_args(tp)
    if origin in (typing.Union, types.UnionType):
        return any(_fits(value, arg) for arg in get_args(tp))
    base = origin or tp
    if base is float:
        return isinstance(value, int | float) and not isinstance(value, bool)
    if base is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if base in (list, tuple):
        if not isinstance(value, list | tuple):
            return False
        args = get_args(tp)
        return not args or args[-1] is Ellipsis or len(args) != 1 or all(
            _fits(item, args[0]) for item in value)
    if isinstance(base, type):
        return isinstance(value, base)
    return True


def _json(value: Any) -> str:
    """Strict JSON: ``NaN`` is no JSON, and ``JSON.parse`` refuses it."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _json_or_refuse(owner: str, name: str, value: Any, *, where: str) -> str:
    try:
        return _json(value)
    except (TypeError, ValueError):
        raise ComponentUsageError(
            f"{owner}.{name}: {where} ({type(value).__name__}) is not JSON. A "
            f"trait carries text, numbers, bools, None, lists and dicts — a "
            f"date travels as its ISO text."
        ) from None


def module_url(cls: type, path: Path) -> str:
    """The address of one of ``cls``'s files, versioned by its content's
    date so a changed module is fetched again."""
    folder = cls.__bz_module_dir__  # type: ignore[attr-defined]
    relative = path.relative_to(folder).as_posix()
    version = format(path.stat().st_mtime_ns, "x")
    return with_base(f"{ROUTE_MODULE}/{cls.__module__}:{cls.__qualname__}/{relative}"
                     f"?v={version}")


def describe_traits(cls: type) -> list[Trait]:
    """The traits of an ``AnyWidget`` subclass, in declaration order."""
    return list(getattr(cls, "__traits__", {}).values())
