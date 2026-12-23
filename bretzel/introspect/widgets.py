"""``bretzel describe module:Class`` — an app's ``AnyWidget``, read.

A widget is the app's own class, not the framework's: ``describe Sheet``
cannot find it by a bare name (nothing says which module declares it), so
it is named the way every entry point names an app object,
``module:attribute`` (:func:`~bretzel.introspect._target.load_target`).

The card says what the Python declares (the traits, their types and
defaults, the files) and what the module plainly does with them (the
``change:`` it listens to, ``msg:custom``, whether it calls
``model.send``) — read by
:func:`~bretzel.components.meta.anywidget.read_module`, never run.
"""

from __future__ import annotations

from dataclasses import dataclass

from bretzel.introspect._signature import default_label
from bretzel.introspect._target import load_target


@dataclass(frozen=True)
class TraitLine:
    name: str
    type: str
    #: The default as Python writes it; ``None`` when the trait is required.
    default: str | None


@dataclass(frozen=True)
class WidgetDetail:
    """An ``AnyWidget`` subclass of the app, and its module."""

    name: str
    target: str
    esm: str
    css: str | None
    traits: tuple[TraitLine, ...]
    #: The traits the module listens to (``model.on("change:<trait>")``).
    listens_to: tuple[str, ...]
    #: ``model.on("msg:custom")``: it hears ``widget.send(...)``.
    hears_messages: bool
    #: ``model.send(...)``: ``on_message=`` receives something.
    sends_messages: bool
    hooks: tuple[str, ...]
    #: The libraries the module imports (its relative imports included).
    libraries: tuple[str, ...]
    #: Those the app's ``vendor/`` does not have.
    missing_libraries: tuple[str, ...]


def describe_widget(target: str) -> WidgetDetail:
    """The card of the ``AnyWidget`` subclass ``target`` names.

    Raises ``KeyError`` when ``target`` names no such class — the error
    the other tiers of :func:`~bretzel.introspect.resolve` raise."""
    from bretzel.components.meta.anywidget import AnyWidget, describe_traits, read_module
    from bretzel.render.libraries import missing_libraries, vendor_near

    try:
        cls, _origin = load_target(target)
    except (ValueError, ImportError) as exc:
        raise KeyError(str(exc)) from None
    if not (isinstance(cls, type) and issubclass(cls, AnyWidget)) or cls is AnyWidget:
        raise KeyError(f"`{target}` is not an AnyWidget subclass.")
    esm = cls.__bz_esm__
    facts = read_module(esm.read_text(encoding="utf-8"))
    folder = cls.__bz_module_dir__
    libraries = cls.__bz_libraries__
    vendor = vendor_near(folder)[0] if libraries else None
    return WidgetDetail(
        name=cls.__name__,
        target=target,
        esm=esm.relative_to(folder).as_posix(),
        css=cls.__bz_css__.relative_to(folder).as_posix() if cls.__bz_css__ else None,
        traits=tuple(
            TraitLine(t.name, t.type_name, None if t.required else default_label(t.default))
            for t in describe_traits(cls)
        ),
        listens_to=facts.listens_to,
        hears_messages=facts.hears_messages,
        sends_messages=facts.sends_messages,
        hooks=facts.hooks,
        libraries=libraries,
        missing_libraries=tuple(missing_libraries(vendor, libraries)),
    )


def render_widget(detail: WidgetDetail) -> str:
    lines = [f"{detail.name}  (AnyWidget, {detail.target})", ""]
    lines.append(f"  module   {detail.esm}" + (f"  ·  style {detail.css}" if detail.css else ""))
    lines.append(f"  hooks    {', '.join(detail.hooks) or '(none: it draws nothing)'}")
    lines.append("")
    lines.append("  traits — a JSON value, a server state field or a ClientState field:")
    for trait in detail.traits or ():
        default = " (required)" if trait.default is None else f" = {trait.default}"
        heard = "   ← change:" + trait.name if trait.name in detail.listens_to else ""
        lines.append(f"    {trait.name}: {trait.type}{default}{heard}")
    if not detail.traits:
        lines.append("    (none)")
    unknown = [n for n in detail.listens_to if n not in {t.name for t in detail.traits}]
    if unknown:
        lines.append(f"    ⚠ the module listens to change:{', change:'.join(unknown)}, "
                     f"which no trait declares")
    lines.append("")
    lines.append("  messages")
    lines.append("    widget.send(content) → msg:custom: "
                 + ("heard" if detail.hears_messages else "NOT listened to by the module"))
    lines.append("    model.send(content) → on_message=: "
                 + ("sent" if detail.sends_messages else "never sent — on_message= stays silent"))
    if detail.libraries:
        lines.append("")
        lines.append(f"  libraries (vendor/)  {', '.join(detail.libraries)}")
        if detail.missing_libraries:
            from bretzel.render.libraries import install_command

            for spec in detail.missing_libraries:
                lines.append(f"    ⚠ {spec} is not in vendor/: `{install_command(spec)}`")
    return "\n".join(lines) + "\n"
