"""With an AI agent: describe a screen, see it, check it, then wire it.

The mockup on this page is not a picture. ``repair_jobs`` is a real
Bretzel screen on invented data, rendered live, and the file shown under
it is the part of this module between the ``repairs`` markers, with a
page and an app around it: the code that runs, so it cannot drift from
what the reader sees. ``test_the_guides_work`` runs that file as a
reader would save it.
"""

from bretzel import page, ui
from examples.docs.features.shell import shell
from examples.docs.guides import included
from examples.docs.lib.article import prose

PATH = "/mockup"

# [repairs]
JOBS = [
    {"customer": "Camille Martin", "bike": "City bike · Gazelle Esprit",
     "problem": "Rear derailleur bent, the chain skips under load",
     "status": "Waiting for parts", "price": 35.0},
    {"customer": "Thomas Leroy", "bike": "Road bike · Trek Domane AL 2",
     "problem": "Brake bleed front and rear, new pads, and a hydraulic hose "
                "that weeps at the lever after every long descent",
     "status": "In progress", "price": 82.5},
    {"customer": "Ana Silva", "bike": "Cargo bike · Urban Arrow Family",
     "problem": "Front puncture", "status": "Ready", "price": 18.0},
    {"customer": "Paul Dubois", "bike": "Kids' bike",
     "problem": "Yearly check before the holidays", "status": "Booked", "price": 30.0},
    {"customer": "Sofia Garnier", "bike": "E-bike · Moustache Samedi 28",
     "problem": "Motor error E-07 at start-up", "status": "In progress", "price": 64.0},
    {"customer": "Marc Fournier", "bike": "Gravel · Specialized Diverge",
     "problem": "Full service", "status": "Ready", "price": 145.0},
]
STATUS_COLORS = {"Booked": "muted", "In progress": "info",
                 "Waiting for parts": "warning", "Ready": "success"}


def price(amount: float) -> str:
    return f"€{amount:,.2f}"


def todays_jobs() -> list[dict]:
    """Invented for the mockup. Wiring replaces this body, and only it."""
    return JOBS


def nothing() -> None:
    ui.notification("Mockup: nothing is saved.")


def repair_jobs() -> None:
    """Today's repair jobs of a bike shop — the screen being decided."""
    jobs = todays_jobs()
    ready = [job for job in jobs if job["status"] == "Ready"]
    with ui.vstack(gap="lg"):
        with ui.hstack(justify="between", align="center", gap="md", wrap=True):
            with ui.vstack(gap="none"):
                ui.heading("Today's repairs", level=2)
                ui.text(f"{len(jobs)} bikes in the workshop", size="sm", color="muted")
            ui.button("New repair", icon_left="plus", on_click=nothing)
        with ui.grid(cols={"base": 1, "md": 3}, gap="md"):
            ui.stat(label="Booked today", value=len(jobs))
            ui.stat(label="Ready to collect", value=len(ready))
            ui.stat(label="Expected today", value=price(sum(job["price"] for job in jobs)))
        with ui.vstack(gap="sm"):
            for job in jobs:
                with ui.card(padding="md"):
                    with ui.hstack(justify="between", align="center", gap="md", wrap=True):
                        # A minimum width: on a phone the status and the price
                        # wrap under the text instead of crushing it.
                        with ui.vstack(gap="xs", classes="min-w-48 flex-1"):
                            with ui.hstack(gap="sm", align="center", wrap=True):
                                ui.text(job["customer"], weight="medium")
                                ui.text(job["bike"], size="sm", color="muted")
                            ui.text(job["problem"], size="sm")
                        with ui.hstack(gap="sm", align="center", classes="shrink-0"):
                            ui.badge(job["status"], variant="soft",
                                     color=STATUS_COLORS[job["status"]])
                            ui.text(price(job["price"]), weight="medium",
                                    classes="tabular-nums")
# [/repairs]


#: The mockup as one file, ``repairs.py``: the screen above with a page
#: and an app around it.
REPAIRS = f"""from bretzel import Bretzel, page, ui


{included("features/mockup.py", "repairs")}


@page("/", title="Today's repairs")
def home() -> None:
    with ui.container(width="lg", classes="py-8"):
        repair_jobs()


app = Bretzel(title="Repairs")
app.include(home)
"""


#: The page. ``[[mockup]]`` is the screen itself, drawn from the code under it.
TEXT = f"""# With an AI agent

If you build with a coding agent such as Claude Code, one way of working suits
Bretzel well. The agent first writes the screen on made-up data, with the same
components the finished app will use. You look at screenshots and ask for
changes. Once the screen is right, the agent connects that same code to your
real data, so nothing is redrawn in between.

## The steps

1. **You describe** who opens the screen, what it shows and what can be done
   from it, in your own words.
2. **The agent mocks it**: the screen on made-up data, with a long label and an
   empty case, and screenshots taken in a real browser.
3. **You check it**: cards or a table? A missing column? A round or two on
   screenshots, before any real logic exists.
4. **The agent wires it**: the made-up data becomes real queries and state. The
   layout stays the one you checked.

## A mockup on this page

The screen below is drawn by Bretzel from the code under it, for a small bike
repair shop. New repair does nothing on purpose: it's a mockup.

[[mockup]]

```python
{REPAIRS}```

`JOBS` holds six made-up jobs, picked to cover what the real screen will meet:
a long description, every status, a price with decimals.

## Then the real data

Once you approve the screen, `repair_jobs()` stays as it is. Only
`todays_jobs()` changes. In the mockup it reads the made-up list:

```python
def todays_jobs() -> list[dict]:
    return JOBS
```

Wired, it reads the database:

```python
from bretzel.state import Topic, reads

REPAIRS = Topic("repairs")


@reads(REPAIRS)
def todays_jobs() -> list[dict]:
    return db.fetch_all(
        "select * from repairs where day = current_date")
```

New repair gets a real function marked `@writes(REPAIRS)`. Put the list in a
`@refreshable` function, and every open screen showing the repairs follows. A
change of design goes back to the mockup first.

## Trying a mockup yourself

Save the file above as `repairs.py`. These commands check it, take screenshots
of it in a browser, and open it:

```bash
python -m pip install "bretzel[probe]"
python -m playwright install chromium
bretzel check repairs.py
bretzel probe repairs:app --out shots
bretzel dev repairs:app
```

## What the agent reads

An agent writes better code when it reads the API of the version you installed
rather than what it remembers. `bretzel describe` prints it: a component with
its parameters, a module with what it holds, the list of what Bretzel can do.
`bretzel check` then reviews what was written.

```bash
bretzel describe button
bretzel describe bretzel.state
bretzel describe capabilities
bretzel check .
```

For an agent on the web, [llms.txt](https://docs.bretzel-py.dev/llms.txt) lists
these pages and the recipes as plain Markdown.

## With Claude Code

The Bretzel plugin teaches Claude Code this way of working. Its companion,
`bretzel-tools`, runs `bretzel check` on each Python file the agent writes and
hands the findings back.

```bash
claude plugin marketplace add JeanHoccart/bretzel
claude plugin install bretzel@bretzel
claude plugin install bretzel-tools@bretzel
```

Then ask, for example:

> I run a small bike repair shop. Show me what a screen listing today's repair
> jobs would look like before you build anything.
"""


@page(PATH, layout=shell, title="With an AI agent · Bretzel docs",
      description="Building a Bretzel screen with an AI coding agent: a mockup on made-up "
                  "data, checked on screenshots, then the same code wired to real data.")
def mockup_page() -> None:
    prose(TEXT, PATH, drawn={"mockup": mockup})


def mockup() -> None:
    with ui.card(padding="lg"):
        repair_jobs()
