"""Shared inspection helper — collapsible Emitted HTML blocks.

Every playground feature page has between 1 and 4 ``Emitted HTML``
blocks in its stateful cards (Server playground / Server events /
Client playground / Client events ; cf. ``playground-pattern.md``).
These blocks are long, syntax-highlighted, and noisy — useful when
you want to inspect the framework's output, distracting when you're
scanning the visual demos.

This module ships :

- :class:`PlaygroundInspector` : a single ``SessionState`` shared
  across every page. ``show_html`` defaults to ``False`` ; flipping
  it once reveals every Emitted HTML block on every page until
  flipped back.
- :func:`control` : one labelled cell of a playground's controls grid —
  a ``ui.form_field`` named after the prop, so a click on the prop's
  name reaches its control and the control is announced by it.
- :func:`emitted_html_block` : the helper feature files call instead
  of writing their own ``ui.text(label) + ui.code(html)`` pair. It
  renders the toggle switch (always visible) followed, only when the
  switch is on, by the label + code.

The toggle row stays visible at all times so the user can always
re-enable inspection after collapsing it. The shared
``PlaygroundInspector`` means flipping the switch on one card flips
it on every card on every page — sticky session-wide preference.
"""

from __future__ import annotations

from bretzel import reload, ui
from bretzel.state import ClientState, SessionState, field


class PlaygroundInspector(SessionState):
    """Session-wide toggle for every Emitted HTML block in the playground.

    A SERVER state, not a ``ClientState``: the blocks are heavy (20 KB and
    more on most pages) and closed by default, so the server must know
    whether to render them at all — the « zone cachée » decision of
    2026-11-14 (``choisir-etat-et-composant.md``): what is hidden and
    heavy, the server does not render. Hidden by ``visible=``, they went
    out with every page for nobody."""

    show_html: bool = field(default=False)


def inspector_toggled() -> None:
    """Flip the preference, and draw the page again with every block open
    or closed — one round trip per toggle.

    Flipped HERE, not carried by the switch: a page holds several blocks,
    so several switches, and a binding would post them all — the untouched
    ones still saying the old value."""
    inspector = PlaygroundInspector()
    inspector.show_html = not inspector.show_html
    reload()


def emitted_html_block(label: str, html_source: str) -> None:
    """One inspection row : ``Show emitted HTML`` switch, then — only when
    it is on — the label and the code block.

    The switch is bound to the shared :class:`PlaygroundInspector`, so
    toggling any block flips all blocks on every playground page at once.
    Closed, the block renders nothing: no hidden code shipped with the
    page."""

    inspector = PlaygroundInspector()
    ui.switch(label="Show emitted HTML", checked=bool(inspector.show_html),
              on_change=inspector_toggled)
    if inspector.show_html:
        with ui.vstack(gap="xs"):
            ui.text(label, color="muted", size="xs")
            ui.code(html_source, lang="html")


def control(label: str):
    """One labelled cell of a controls grid: the prop's name above whatever
    the caller puts in the ``with``. A ``ui.form_field``, so the name is the
    control's label: a click on it reaches the control, and the control is
    announced by it (a bare ``ui.text`` above did neither)."""
    return ui.form_field(label=label)


class ClientHandlerRuns(ClientState, persist="memory"):
    """How many times a bench's client handler ran."""

    count: int = field(default=0)


def client_handler():
    """The client half of a bench's ``on_*`` (its ``client`` / ``both``
    modes): a client action, counted in the browser, no round trip. It
    used to be a raw ``classList.toggle('ring-4')`` string; an ``on_*``
    takes Python functions and client actions only (2026-12-05), and the
    emitted HTML shows the directive it lands as."""
    return ClientHandlerRuns().count.increment()
