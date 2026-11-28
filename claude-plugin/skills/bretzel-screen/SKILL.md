---
name: bretzel-screen
description: Use when the user asks for a new screen, page, view, form, dashboard or feature UI in a Bretzel app, or wants to see what an app or screen would look like before it is built ("make me a mockup", "show me the screen first", "design the page for X"), and when they approve a mockup ("build it", "wire it"). Builds a real Bretzel mockup on invented data, gets it validated from screenshots, then turns that same code into the working screen.
---

# A new screen: mockup, validation, then the code

In Bretzel a mockup is not a drawing: it is a throwaway Bretzel page on
invented data, made of the very components, theme and layout the app will
ship. What the user validates is what they get — nothing is redrawn when it
is wired. Do ONE screen at a time, and never chain to the next screen without
the user's validation.

## 1. Understand the screen

What it is for, who opens it, what it shows, what can be done from it. Infer
what you can from the app (its features, its data); ask only what you
cannot, in one short message.

- **How the user works today, not what the category offers.** Ask which
  actions they really use in the tool this screen replaces. A mail screen
  for someone who only marks as read and archives has two actions, not the
  twenty of a full mail client.
- **One screen, one job.** If the request bundles several screens (a list,
  an agenda, a to-do, an assistant), say so and start with one. Agree on
  the app's shell first when there is none.
- **Nothing invented.** The first mockup holds what was asked and nothing
  else, as light as it can be. Features you think of go in the message as
  questions, not on the screen: adding later is cheap, removing what the
  user never wanted costs their trust.
- **Look at the references.** For each gesture the screen offers (picking
  recipients, a folder, a long list, a separator, a scrollbar), check how
  two or three established products do it, say which you follow, and
  recommend. A plain select where every real product has a token field is
  the kind of first draft that has to be redone.

## Compose the page

Every screen, polished or not. A page where nothing is broken can still
look unfinished, and the eye sees these at once:

- **One size step per zone.** A card, a toolbar, a form: its fields and
  buttons share one `size=`. A table takes the step of the toolbar above
  it (its header and rows then have that toolbar's height), and the
  actions inside its rows take the step below (`size="sm"` in an `md`
  table). Never a `select` at `sm` beside buttons at `lg` in one card.
- **The panels of a row fill their cell.** Cards side by side end on the
  same line: a column of cards beside a taller one gives its last card
  `flex-1`; a grid inside a stretched card takes `h-full auto-rows-fr`; a
  tile whose content must spread uses `justify="between"`. A card that
  cannot fill its height honestly is not stretched (`align="start"` on
  the row) rather than left with a hole at its foot.
- **A polished screen starts from a reference.** When the user wants it
  to look good, follow "When the look matters" below: a reference first,
  never taste alone.

`bretzel probe` checks the first two on every page, at both window
sizes: the bottoms of a row, a stretched panel left empty, a table
against its rows and its toolbar, and the size steps of each panel. Each
red line names the panel and the fix.

## When the look matters

When the user wants a polished screen ("a nice dashboard", "like this
shot"), taste is not a method: a screen written straight off comes out as
the generic average, with bottoms that do not line up and empty panels.
And a screen that imitates a showcase shot halfway (its colours, Bretzel's
defaults everywhere else) looks poorer than a plain screen that is
coherent. What makes an application screen look good is restraint and
precision, not ornament.

### The page grammar

1. **One idea per page.** A title, one sentence, one main action on the
   right; then, if needed, a toolbar; then the content. Few kinds of
   blocks: a row of identical key figures, one chart, one collection.
   Each extra kind of widget must earn its place; a page is not a poster.
2. **Two alignment lines.** Every block of the page starts on the same
   left edge and ends on the same right edge: the title, the toolbar, the
   grid. The main action, a counter and the end of the grid share the
   right one.
3. **Few text sizes.** A page title, the section titles, the body, the
   secondary text in muted, and at most one display size for key figures:
   five in all, plus the small labels of badges and a breadcrumb.
4. **Air between sections, tight inside.** The gap between the header,
   the toolbar and the content is clearly larger than the gaps inside a
   card. Leave empty space empty; do not stretch a block to fill a hole.
5. **Repetition.** A collection is identical units (same height, same
   structure, truncated text) — the rhythm is what reads as designed.
6. **One accent, spent sparingly.** The accent colour goes to the one
   main action and to the active place in the navigation; status colours
   only to statuses; neutrals everywhere else. One solid button per page.
7. **One height per row.** The search, its filters and the counter beside
   them share one height.

### The steps

Follow them in order, and put the first two in your message before any
code.

1. **A reference.** For the style: an identity of the theme studio, or
   one made for the app, applied whole — never a shot imitated halfway. A
   screenshot or a real product gives the structure (which zones, in what
   order), not the style. None? Propose two or three, as images, and let
   the user pick.
2. **The zone plan.** A short table: each zone of the screen → the
   component that carries it (`toggle_group` for an icon rail or a pill
   nav, `stat` for a key figure, `table` under its toolbar for a list,
   `card` for a panel, a chart). A sidebar only when the app has many
   sections; an icon rail otherwise.
3. **The theme first.** Every colour (`semantic`, `semantic_dark`,
   `palette`), the density (`spacing`, `text`), the radii (`shape`), the
   font and the look of each component (`components=`: its slots,
   variants and sizes) live in the app's `Theme`. The page writes no colour
   and no text size: light and dark then follow by themselves.
4. **The grid, fixed before writing.** The columns of each row; one size
   step per zone (a toolbar and the table under it share theirs); what
   stretches. The panels of a row end on the same line: the last card of a
   column takes `flex-1`, a grid inside a stretched card takes
   `h-full auto-rows-fr`, and a tile whose content must spread over its
   height uses `justify="between"`.
5. **Write it**, components as they are. `classes=` only for the layout no
   prop covers (a span, a fill, a fit), never to restyle a component: a
   look goes in the theme, once.
6. **Measure, do not eyeball.** After `bretzel check` and `bretzel probe`,
   run the composition script of this skill (`scripts/composition.py` in
   its base directory):

   ```bash
   py <skill dir>/scripts/composition.py http://127.0.0.1:<port>/ --source mockups/<screen>.py --out mockups/shots/<screen>
   ```

   The probe already judged the bottoms, the fill, the tables and the
   size steps (see "Compose the page"). In light and dark, the script
   measures the rest: a table header on the wrong side of its column, a
   control sticking out of its panel, the contrast of each text on its
   surface, the colours or text sizes written in the page, and the grammar
   of the page column (text sizes, solid buttons, shared edges, the air
   between sections). Each finding says how to fix it; fix them all, rerun
   until it prints 0. With a reference image,
   compare both at the same size, zone by zone, never on a thumbnail.
7. **Show** the light screenshot beside the reference, and say what was
   not verified.

## 2. Write the mockup

One file, `mockups/<screen>.py` (with an empty `mockups/__init__.py`), its
own app, no state, no database:

```python
"""Mockup — the ticket list. Invented data, no state, nothing saved."""

import sys

from bretzel import Bretzel, page, ui

TICKETS = [
    {"id": 1042, "title": "Invoice PDF is blank for orders over 100 lines", "status": "Open"},
    {"id": 1041, "title": "Login loops on Safari", "status": "In progress"},
    {"id": 1039, "title": "Export", "status": "Done"},
]
COLORS = {"Open": "warning", "In progress": "info", "Done": "success"}


def open_tickets() -> list[dict]:
    return TICKETS  # invented — wiring changes this line, not the page


def nothing() -> None:
    ui.notification("Mockup: nothing is saved.")


@page("/", title="Tickets — mockup")
def tickets() -> None:
    with ui.container(width="lg", classes="py-8"):
        with ui.vstack(gap="md"):
            ui.heading("Tickets", level=1)
            for ticket in open_tickets():
                with ui.card():
                    with ui.hstack(gap="sm", justify="between"):
                        ui.text(f"#{ticket['id']} {ticket['title']}")
                        ui.badge(ticket["status"], color=COLORS[ticket["status"]])
            ui.button("New ticket", on_click=nothing)


app = Bretzel(title="Mockup", secret_key="mockup-only-not-a-real-secret", mode="dev")
app.include(sys.modules[__name__])
```

- **Data that looks real**: plausible names and volumes, a long label, an
  empty case, a number that does not fit — the cases the real screen meets.
- **The app's real look**: if the app passes a `theme=` or a layout, the
  mockup uses the same. Reuse the app's components and helpers when they
  exist.
- **Data behind one function**: the page reads it through a function
  (`open_tickets()`), never the constant itself — wiring then changes that
  function alone.
- Handlers are module-level no-ops (a notification at most). The layout,
  the hierarchy and the words are what is being decided.
- **Components as they are.** Props (`variant=`, `size=`, `gap=`,
  `align=`) first, no `classes=` in a first draft but for the layout no
  prop covers; a look the app wants goes in its theme. When the screen needs a
  component Bretzel does not have, or one that cannot do it without
  forcing classes, say so in the message — do not stand in with the
  nearest one (a select for recipients, a textarea for rich text).

## 3. Show it

```bash
bretzel check mockups/<screen>.py
bretzel probe mockups.<screen>:app --out mockups/shots/<screen>
```

The probe drives a real browser and writes `f1-light.png` and
`f1-dark.png`. Before the user sees anything, check it yourself:

- **Measure, do not eyeball.** In the browser, read the boxes
  (`getBoundingClientRect`): the gaps between repeated rows are equal, the
  space on each side of a separator or a scrollbar matches, edges that
  should line up do, sibling buttons share their radius and height.
- **Narrow it.** Load the page at the smallest width the user has, and
  again in between: nothing passes under another element, nothing comes
  out on the far side, a long label truncates instead of pushing.
- **Play the gestures.** A screenshot shows none of these: click each
  action and look at what remains (an archived item leaves the reading
  pane too), check the focus lands where typing starts (the reply box after
  "Reply"), double-click whatever creates or sends (it happens once), and
  try selecting the text the user will want to copy.

Then give the user the two screenshot paths, three lines on the choices
made, and ask for their validation or changes. When they ask a question
("should the scrollbar show?", "a card or not?"), answer it in that same
round with what the references do and your recommendation. Iterate in
rounds until they say yes. `bretzel dev mockups.<screen>:app` lets them
click through it themselves.

## 4. Wire it

Once validated — the user says "build it" — move the page into the app as
its own feature (see the `bretzel` skill, "Write in this shape"): the same
component tree; the data function now returns typed state or a real query,
and the no-op handlers become real ones — `@idempotent` on every handler
that creates, sends or pays.
Do not redesign while wiring; a change of design goes back to step 2.

## 5. Check it against the mockup

```bash
bretzel check <package>
bretzel probe <module>:app --route /<screen> --out shots/<screen>
```

Compare the new screenshots with the validated ones and report the
differences, if any. Then the mockup file can go (or stay in `mockups/` as
the record of what was agreed).
