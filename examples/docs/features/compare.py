"""How Bretzel compares — the positioning page.

What a reader comparing Python UI frameworks needs: where each one keeps
the interface's state, how the browser follows, what has to be built,
what ships in the box — and when the OTHER framework is the better pick.

Every statement about another project comes from its own documentation,
listed at the bottom with the month it was read. No benchmark, no
adjective: a choice and its trade-off. When one of those projects changes,
this page is wrong until someone re-reads the sources — hence the month.
The count of Bretzel's components is read from ``ui``.
"""

from bretzel import page
from bretzel.introspect import ComponentInfo, describe_components
from examples.docs.features.shell import shell
from examples.docs.lib.article import prose
from examples.docs.lib.blocks import table

PATH = "/compare"

CHECKED_IN = "October 2026"

# (framework, where the interface lives, browser <-> server,
#  JavaScript build, components in the box). A cell is a few words: the
# table is read at a glance, and "Which one, when" says the rest.
GRID: tuple[tuple[str, str, str, str, str], ...] = (
    ("Bretzel", "Typed state on the server", "HTTP, one-way stream for updates",
     "None", "{components}, charts included"),
    ("NiceGUI", "UI objects on the server", "WebSocket", "None", "Yes, from Quasar"),
    ("Reflex", "State on the server, a React app in the browser", "WebSocket",
     "Next.js, run for you", "50+, many from Radix UI"),
    ("FastHTML", "Functions that return HTML", "HTTP with HTMX", "None", "None built in"),
    ("Streamlit", "A script that reruns on each click", "WebSocket", "None", "Yes, widgets"),
)

# (framework, choose it when…, choose Bretzel when…)
CHOICES: tuple[tuple[str, str, str], ...] = (
    ("NiceGUI",
     "you want a proven toolkit with a large community and component set, "
     "and you like manipulating UI element objects directly.",
     "you would rather declare typed state and let the parts of the page "
     "that read it be drawn again, keep a plain HTTP app, and have several "
     "windows follow the same change."),
    ("Reflex",
     "you want the React ecosystem: wrapping existing React components and "
     "a frontend that runs as a client-side app.",
     "you would rather not build or operate a Next.js frontend, and want the "
     "server to render HTML fragments directly from your Python state."),
    ("FastHTML",
     "you want to stay close to HTML and HTMX, with little abstraction, and "
     "assemble your own pieces.",
     "you want what sits on top: state that lasts a page, a session, a user "
     "or the whole app, parts of the page drawn again when their data "
     "changes, windows kept in step, forms, sign-in and components."),
    ("Streamlit",
     "rerunning a script is the right mental model — data exploration, "
     "quick dashboards — and you value its very large ecosystem.",
     "the app outgrows reruns: state that lasts as long as you say, one part "
     "of the page updated instead of the whole script rerun, navigation, and "
     "several people working on the same data."),
)

NOT_YET: tuple[str, ...] = (
    "It is an alpha: its API can change from one release to the next, and "
    "only the latest one gets fixes.",
    "It has one maintainer and few users, so fewer answers are already "
    "written on the web than for the projects above.",
    "No ORM: bring SQLAlchemy, Tortoise or asyncpg.",
    "No WebSocket: clicks are HTTP requests, and the server pushes changes "
    "over a one-way stream (server-sent events).",
    "Python 3.12 or newer.",
)

SOURCES: tuple[tuple[str, str], ...] = (
    ("NiceGUI — configuration & deployment",
     "https://nicegui.io/documentation/section_configuration_deployment"),
    ("Reflex — introduction", "https://reflex.dev/docs/getting-started/introduction/"),
    ("Reflex — architecture", "https://reflex.dev/blog/2024-03-21-reflex-architecture/"),
    ("FastHTML — documentation", "https://www.fastht.ml/docs/"),
    ("Streamlit — client-server architecture",
     "https://docs.streamlit.io/develop/concepts/architecture/architecture"),
    ("Streamlit — Session State",
     "https://docs.streamlit.io/develop/concepts/architecture/session-state"),
)


@page(PATH, layout=shell,
      title="How Bretzel compares · Bretzel docs",
      description="How Bretzel, a server-driven Python web framework, compares with NiceGUI, Reflex, FastHTML and Streamlit: where state lives, transport, build step, components, and when to pick each.")
def compare_page() -> None:
    components = sum(isinstance(info, ComponentInfo) for info in describe_components())
    grid = table(("Framework", "Where the interface lives", "Browser and server",
                  "JavaScript build", "Components"),
                 (tuple(cell.format(components=components) for cell in row) for row in GRID))
    choices = "\n\n".join(
        f"### Bretzel or {name}\n\nChoose {name} when {theirs}\n\nChoose Bretzel when {ours}"
        for name, theirs, ours in CHOICES
    )
    not_yet = "\n".join(f"- {line}" for line in NOT_YET)
    sources = "\n".join(f"- [{label}]({url})" for label, url in SOURCES)
    prose(f"""# How Bretzel compares

Several Python frameworks build web interfaces without a separate JavaScript
app. They differ on one question above all: where the interface's state lives,
and how the browser follows it. Here is each one's choice, taken from its own
documentation, so you can pick the one that fits. Bretzel is the youngest.

## At a glance

{grid}

The same helpdesk was built in these five and three other stacks, then
measured: [lines of code, speed, memory](https://bretzel-py.dev/shootout/), and
where Bretzel loses.

## Which one, when

{choices}

## When Python is not enough

A map, an editor, a formula: some screens need JavaScript. In Bretzel it goes
in one place, an `AnyWidget`: a Python class whose fields follow your state,
and a JavaScript module next to it, written in the format of the
[anywidget](https://anywidget.dev/en/afm/) project. A library such as Leaflet
is copied once into the app's `vendor/` folder by `bretzel vendor add leaflet`:
no npm, and nothing loaded from another site. See
[Your own JavaScript](/javascript).

## Where Bretzel is not the right pick today

{not_yet}

## See it for yourself

Open the [Kanban](https://demo.bretzel-py.dev) in two windows of the same
browser: drag a card in one, and the other follows. It's one Python app, with
no JavaScript written.

What this page says of the other projects comes from their own documentation,
read in {CHECKED_IN}:

{sources}

Something wrong or out of date?
[Open an issue on GitHub](https://github.com/JeanHoccart/bretzel/issues) and it
will be corrected.
""", PATH)
