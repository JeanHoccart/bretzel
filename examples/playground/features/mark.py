"""``Mark`` test bench.

Six cards : Reference / Edge cases / Composability / A11y / Server
playground / Client playground. One prop, ``text`` (positional,
str | ClientBinding | Component), bindable like ``ui.text``'s. No
events, no size or colour : the line around it decides those.
"""

from bretzel import refreshable, ui
from bretzel.render import serialize_html
from bretzel.state import ClientState, PageState, field

from examples.playground.features.inspection import control, emitted_html_block


PATH = "/mark"


class MarkPlayground(PageState):
    content:     str = field(default="Dupont")
    # Escape hatches.
    classes:     str = field(default="")
    custom_id:   str = field(default="")
    aria_label:  str = field(default="")
    style:       str = field(default="")
    extra_attrs: str = field(default="")
    # Universal modifiers.
    visible:     str = field(default="on")
    tooltip:     str = field(default="")


class MarkClient(ClientState, persist="memory"):
    """Mirror of Mark's bindable ``text``."""

    content: str = field(default="live match")


def parse_extra_attrs(blob: str) -> dict:
    result: dict = {}
    for raw in blob.splitlines():
        line = raw.strip()
        if not line or "=" not in line:
            continue
        key, _, value = line.partition("=")
        result[key.strip()] = value.strip()
    return result


def build_preview(state: MarkPlayground):
    kwargs: dict = {}
    if state.classes:
        kwargs["classes"] = state.classes
    if state.custom_id:
        kwargs["id"] = state.custom_id
    if state.style:
        kwargs["style"] = state.style
    attrs: dict = {}
    if state.aria_label:
        attrs["aria-label"] = state.aria_label
    attrs.update(parse_extra_attrs(state.extra_attrs))
    if attrs:
        kwargs["attrs"] = attrs
    if state.tooltip:
        kwargs["tooltip"] = state.tooltip
    if state.visible == "off":
        kwargs["visible"] = False
    with ui.text() as line:
        ui.text("Invoice for ")
        ui.mark(state.content, **kwargs)
        ui.text(", paid on 3 March.")
    return line


@refreshable
def server_panel() -> None:
    state = MarkPlayground()

    with ui.grid(cols={"base": 1, "sm": 2, "md": 3}, gap="md"):
        with control("text"):
            ui.input(value=state.content)
        with control("classes"):
            ui.input(value=state.classes, placeholder="font-semibold")
        with control("id"):
            ui.input(value=state.custom_id, placeholder="my-mark")
        with control("aria-label"):
            ui.input(value=state.aria_label, placeholder="Search match")
        with control("style"):
            ui.input(value=state.style, placeholder="padding-inline: 2px")
        with control("extra_attrs (one per line, key=value)"):
            ui.textarea(value=state.extra_attrs, rows=3,
                        placeholder="data-test=mark")
        with control("tooltip"):
            ui.input(value=state.tooltip, placeholder="Matched in the client name")
        with control("visible"):
            ui.select(value=state.visible,
                      options=[("on", "True (default)"),
                               ("off", "False (skip render)")])

    ui.divider()

    with ui.flex(justify="center", align="center"):
        build_preview(state)

    ui.divider()

    emitted_html_block("Emitted HTML", serialize_html(build_preview(state)))


def page() -> None:
    with ui.container():
        with ui.vstack():
            ui.heading("Mark", level=1)
            ui.text(
                "The HTML <mark>: a run of text highlighted inside its line. "
                "The highlight is the warning colour's mark step, the ink stays "
                "the parent's.",
                color="muted",
            )

            # ── Card 1 — Reference ──────────────────────────────────
            with ui.card():
                with ui.vstack():
                    ui.heading("Reference", level=2)
                    ui.text("Inside a composed ui.text, under each modifier "
                            "of the line.", color="muted", size="sm")

                    ui.heading("Plain line", level=3)
                    with ui.text():
                        ui.text("Invoice for ")
                        ui.mark("Dupont")
                        ui.text(" is settled.")

                    ui.heading("The line's colour, size and weight", level=3)
                    with ui.vstack(gap="sm"):
                        for color in ("muted", "primary", "error"):
                            with ui.text(color=color):
                                ui.text(f"{color}: invoice for ")
                                ui.mark("Dupont")
                        for size in ("xs", "lg", "2xl"):
                            with ui.text(size=size):
                                ui.text(f"{size}: invoice for ")
                                ui.mark("Dupont")
                        with ui.text(weight="bold"):
                            ui.text("bold: invoice for ")
                            ui.mark("Dupont")

            # ── Card 2 — Edge cases ─────────────────────────────────
            with ui.card():
                with ui.vstack():
                    ui.heading("Edge cases", level=2)

                    ui.heading("Empty text", level=3)
                    with ui.text():
                        ui.text("before ")
                        ui.mark("")
                        ui.text(" after")

                    ui.heading("HTML-special characters (escaped)", level=3)
                    ui.mark("<script>alert(1)</script>")

                    ui.heading("A match that wraps across lines", level=3)
                    with ui.text(classes="max-w-48"):
                        ui.text("The customer ")
                        ui.mark("Établissements Dupont et fils réunis")
                        ui.text(" ordered twice.")

                    ui.heading("Several matches, back to back", level=3)
                    with ui.text():
                        ui.mark("Du")
                        ui.mark("pont")
                        ui.text(" and ")
                        ui.mark("dupont")

            # ── Card 3 — Composability ──────────────────────────────
            with ui.card():
                with ui.vstack():
                    ui.heading("Composability", level=2)
                    ui.text("A composed line goes wherever a text goes.",
                            color="muted", size="sm")

                    ui.heading("Button label", level=3)
                    with ui.hstack():
                        with ui.text() as label:
                            ui.text("Open ")
                            ui.mark("INV-2041")
                        ui.button(label, variant="outline")

                    ui.heading("Link", level=3)
                    with ui.text() as anchor:
                        ui.text("Contract with ")
                        ui.mark("Dupont")
                    ui.link(anchor, href="#")

                    ui.heading("Table cell", level=3)
                    ui.table(
                        columns=[ui.column("client", label="Client",
                                           render=client_cell),
                                 ui.column("total", label="Total", align="right")],
                        rows=[{"client": "Dupont SA", "total": "€4,280"},
                              {"client": "Martin & Dupont", "total": "€920"}],
                    )

                    ui.heading("Icon inside the mark", level=3)
                    with ui.text():
                        ui.mark(ui.icon("star", size="sm"))
                        ui.text(" starred")

            # ── Card 4 — A11y ───────────────────────────────────────
            with ui.card():
                with ui.vstack():
                    ui.heading("A11y", level=2)
                    ui.text(
                        "A real <mark>: assistive technology may announce it "
                        "as highlighted. The highlight is a background, so "
                        "the text keeps the contrast of its line.",
                        color="muted", size="sm",
                    )
                    with ui.text(tag="p"):
                        ui.text("Three results for ")
                        ui.mark("dupont")
                        ui.text(".")

            # ── Card 5 — Server playground ──────────────────────────
            with ui.card():
                with ui.vstack():
                    ui.heading("Server playground", level=2)
                    ui.text("Every escape hatch is wired to a control ; the "
                            "preview and the emitted HTML refresh on every "
                            "change.", color="muted", size="sm")
                    server_panel()

            # ── Card 6 — Client playground ──────────────────────────
            with ui.card():
                with ui.vstack():
                    ui.heading("Client playground", level=2)
                    ui.text("The text bound to a ClientState field: a "
                            "bz-text span inside the <mark>, rewritten on "
                            "every keystroke, no round-trip.",
                            color="muted", size="sm")
                    client = MarkClient()
                    with control("text"):
                        ui.input(value=client.content, placeholder="Live match")

                    ui.divider()

                    with ui.flex(justify="center", align="center"):
                        with ui.text():
                            ui.text("Searching for ")
                            ui.mark(client.content)

                    ui.divider()

                    emitted_html_block(
                        "Emitted HTML — the bz-text span bound to "
                        "$bz.state.MarkClient.default.content.",
                        serialize_html(ui.mark(client.content)),
                    )


def client_cell(value, row):
    with ui.text() as line:
        before, _, after = value.partition("Dupont")
        ui.text(before)
        ui.mark("Dupont")
        ui.text(after)
    return line
