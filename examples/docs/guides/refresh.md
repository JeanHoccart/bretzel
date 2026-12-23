# Redrawing the page

After an action, Bretzel draws again the parts of the page whose data
changed, and only those. You mark those parts once, with `@refreshable`.
A part knows by itself when it has to change; you can also tell it, and
some values the page can follow without asking the server at all.

## A refreshable part

A function marked `@refreshable` remembers which state it read while it
was drawn. When an action changes one of those states, the function runs
again and its new HTML replaces the old one.

```python
from bretzel import refreshable, ui
from bretzel.state import SessionState, field


class Cart(SessionState):
    items: list[str] = field(default_factory=list)


@refreshable
def cart_summary() -> None:
    ui.text(f"{len(Cart().items)} items")


def add_to_cart(product_id: str) -> None:
    Cart().items.append(product_id)
```

You don't list what to redraw. Changing a list in place, as above, counts
as a change too.

## Data that isn't state

Bretzel can't see a change in your database. Name the data with a
`Topic`, mark the functions that read it and the ones that change it:

```python
from bretzel.state import Topic, reads, writes

CONTACTS = Topic("contacts")


@reads(CONTACTS)
def contacts() -> list[dict]:
    ...


@writes(CONTACTS)
def rename(contact_id: int, name: str) -> None:
    ...
```

Once `rename` returns without an error, every refreshable part that
called `contacts()` is drawn again. Bretzel never looks at the storage,
so it works the same with a database, a file or an outside API.
`bretzel check` warns when a topic has readers but no writers, or the
other way round.

## Redrawing by hand

When the change comes from somewhere Bretzel doesn't follow, say so with
`refresh`:

```python
from bretzel import refresh, refreshable, ui


@refreshable
def price_table() -> None:
    ui.text("Prices")


def reload_prices() -> None:
    refresh(price_table)
```

`refresh(CONTACTS)` does the same for every part that reads a topic.

## Other tabs and other people

A part is drawn again in every open tab that shows it, as far as the
state it read is shared:

- `PageState`: only the tab that clicked, in the answer to the click.
- `SessionState` and `UserState`: the other tabs of that person too.
- `AppState` and topics: every tab, for everyone. The server sends a short
  signal over a stream that stays open, and each tab asks for its new
  part.

Nothing to set up. Only the signal crosses between people: each tab then
draws the part with its own session, so nobody receives data meant for
someone else.

## Following a value in the browser

A `ClientState` field read during a render isn't a plain value: it's a
link to the value in the browser. Pass it to a component, and the
component follows it with no request.

```python
from bretzel import ui
from bretzel.state import ClientState, field


class Counter(ClientState):
    n: int = field(default=0)


c = Counter()
ui.button("+1", on_click=c.n.increment())
ui.text(c.n)
ui.badge("More than three", visible=c.n > 3)
```

`c.n > 3` is turned into a small expression the browser evaluates each
time `n` changes. Use `&`, `|` and `~` instead of `and`, `or` and `not`,
and put each comparison in brackets: `(c.n > 0) & (c.n < 10)`. Don't put
the link in an f-string: `ui.text(c.n)` follows the value,
`ui.text(f"{c.n}")` would be refused. [Client expressions](/expressions)
lists everything you can write.

## Every few seconds

`ui.interval` calls a function at a steady pace. It's invisible, and it
lives as long as the page is open.

```python
from bretzel import refreshable, ui
from bretzel.state import AppState, ClientState, field


class Metrics(AppState):
    running: int = field(default=0)


class Monitoring(ClientState):
    on: bool = field(default=True)


@refreshable
def board() -> None:
    ui.text(f"{Metrics().running} jobs running")


def sample() -> None:
    Metrics().running = 3


m = Monitoring()
board()
ui.switch(label="Refresh", checked=m.on)
ui.interval(on_tick=sample, seconds=5, disabled=~m.on)
```

Every tick is a request, so fifty open tabs ticking each second make fifty
requests a second. When the data only changes now and then, a topic costs
less: the server speaks when it has something new. And when the page
closes, the interval stops.

For work that must finish whatever the page does, mark a function
`@background` and schedule it from an action. It runs once the answer is
sent, so the click isn't kept waiting:

```python
from bretzel import background


@background
def send_report(email: str) -> None:
    ...  # slow: build the file, send the mail


def ask_for_report() -> None:
    send_report.schedule(email="ana@example.com")
```
