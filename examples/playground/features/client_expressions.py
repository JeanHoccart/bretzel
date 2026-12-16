"""``/client-expressions`` — Python methods on a client field, run by the browser.

A ``ClientState`` field read in a render is a binding; its methods are
Python's (``.strip()``, ``[:20]``, ``.format(",.2f")``…) and the browser
evaluates them, as Python would, on every change — no request. Each card
shows one family: text, a list of labels, a table, numbers.

Each live value carries ``data-demo="<name>"`` so a browser test reads it.
"""

from bretzel import ui
from bretzel.state import ClientState, field

PATH = "/client-expressions"

LABELS = ["urgent", "billing", "bug"]

STATUSES = [("open", "Open"), ("pending", "Pending"), ("done", "Done")]

#: What each status promises the customer — the table ``.lookup`` reads.
PROMISES = {
    "open": "We reply within 4 hours",
    "pending": "Waiting for your answer",
    "done": "Closed — reopen by replying",
}


class Draft(ClientState):
    subject: str = field(default="  Re: printer on floor 3 is jammed again ")
    labels: list[str] = field(default_factory=lambda: ["bug"])
    status: str = field(default="open")
    amount: float = field(default=1234.5)
    rate: float = field(default=0.256)


def live(label: str, value: object, name: str) -> None:
    """One line: what is computed, and its live value."""
    with ui.hstack(gap="sm", align="baseline"):
        ui.text(label, color="muted", size="sm", classes="w-72 shrink-0 font-mono")
        ui.text(value, attrs={"data-demo": name})


def page() -> None:
    draft = Draft()
    with ui.container(width="lg"), ui.vstack(gap="lg"):
        ui.heading("Client expressions", level=1)
        ui.text(
            "Python methods on a ClientState field, evaluated in the "
            "browser on every change — no request. A missing value reads "
            "as empty instead of breaking the page.",
            color="muted",
        )

        with ui.card(), ui.vstack(gap="sm"):
            ui.heading("Text", level=2)
            with ui.form_field(label="Subject"):
                ui.input(value=draft.subject, attrs={"data-demo": "subject"})
            live("subject.strip().length()", draft.subject.strip().length() + " / 80", "count")
            live("subject.strip()[:20]", draft.subject.strip()[:20], "preview")
            live("subject.strip().upper()", draft.subject.strip().upper(), "upper")
            live(
                'subject.strip().startswith("Re:")',
                draft.subject.strip().startswith("Re:").then_else("a reply", "a new ticket"),
                "reply",
            )
            with ui.hstack():
                ui.button(
                    "Clean the subject",
                    variant="outline",
                    size="sm",
                    on_click=draft.subject.set(draft.subject.strip()),
                )

        with ui.card(), ui.vstack(gap="sm"):
            ui.heading("A list of labels", level=2)
            with ui.hstack(gap="sm"):
                for label in LABELS:
                    ui.button(
                        label,
                        variant="outline",
                        size="sm",
                        on_click=draft.labels.toggle(label),
                        attrs={"data-demo": f"toggle-{label}"},
                    )
            live('labels.join(", ")', draft.labels.join(", ", empty="(no label)"), "labels")
            live(
                'labels.contains("urgent")',
                draft.labels.contains("urgent").then_else("yes", "no"),
                "urgent",
            )
            live("labels[-1]", draft.labels[-1] | "—", "last")

        with ui.card(), ui.vstack(gap="sm"):
            ui.heading("A table", level=2)
            ui.toggle_group(value=draft.status, options=STATUSES, attrs={"aria-label": "Status"})
            live(
                "status.lookup(PROMISES)",
                draft.status.lookup(PROMISES, "Unknown status"),
                "promise",
            )

        with ui.card(), ui.vstack(gap="sm"):
            ui.heading("Numbers, in the page's language", level=2)
            with ui.form_field(label="Amount"):
                ui.number_input(value=draft.amount, step=0.01, attrs={"data-demo": "amount-field"})
            live('amount.format(",.2f")', draft.amount.format(",.2f"), "amount")
            live('round(amount).format(",d")', round(draft.amount).format(",d"), "whole")
            live('rate.format(".1%")', draft.rate.format(".1%"), "rate")
            live("round(amount * rate, 2)", round(draft.amount * draft.rate, 2), "share")
