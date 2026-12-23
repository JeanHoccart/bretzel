# State

The data a page shows lives in state classes. You declare the fields once,
change them in your functions, and the parts of the page that read them are
drawn again. This page is about where that data lives and how long it lasts.

## Four places on the server

You pick the place by the class you inherit from. The fields work the same
way in all four; only who shares them, and for how long, changes.

| Class | Shared by | Kept until |
|---|---|---|
| `PageState` | one open page | a reload, another page, or an hour left alone |
| `SessionState` | one browser | a day without a visit |
| `UserState` | one signed-in person, on all their devices | you clear it (it needs [sign-in](/auth)) |
| `AppState` | everyone | you clear it |

Start with `PageState`, and move up only when someone else needs to see the
data. By default all of it lives in memory, so a restart forgets it (see
*Keeping state across restarts*, below).

## Declaring fields

Every field goes through `field(...)`: `default=` for a plain value,
`default_factory=` for a list or a dict. A bare `count: int = 0` is refused
when the class is imported, with an error that says so.

```python
from bretzel.state import SessionState, computed, field, validator


class Cart(SessionState):
    items: list[dict] = field(default_factory=list)
    coupon: str = field(default="")
    discount: float = field(default=0.0)

    @validator("coupon")
    def clean_coupon(self, value: str) -> str:
        return value.strip().upper()

    @computed
    def total(self) -> float:
        raw = sum(item.get("price", 0.0) for item in self.items)
        return raw * (1 - self.discount)
```

A `@validator("field")` runs on every write to that field and returns the
value to keep. Forget the `return` and the field becomes `None`. A
`@computed` value is worked out from the other fields when it's read.

To read or change the state, call the class: `Cart()` gives the cart of
this browser, and `Cart().coupon = "WELCOME"` changes it.

Fields keep their type. A `date`, a `Decimal`, a `UUID` or one of your
enums comes back as itself, not as a string. For a type of your own, call
`register_type(MyType, encode=..., decode=...)` once at startup.

## When two people write at once

Two requests that change the same field at the same moment don't see each
other, and one change is lost. For a total that only goes up, declare the
field additive and Bretzel adds both changes:

```python
from bretzel.state import AppState, field


class Visits(AppState):
    views: int = field(default=0, merge="add")
```

When the change depends on what you read, like removing an item from a
list, take the lock. Inside the block you read fresh data, and a second
request waits until you're done.

```python
from bretzel.state import AppState, field


class Tasks(AppState):
    items: list[dict] = field(default_factory=list)


def delete(task_id: int) -> None:
    with Tasks.lock() as tasks:
        tasks.items = [t for t in tasks.items if t["id"] != task_id]
```

`bretzel check` warns when an `AppState` counter is increased without
`merge="add"`, because that mistake never shows on its own.

## Keeping state across restarts

By default the state lives in memory, and a restart forgets it. Give the app
a place to keep it:

```python
from bretzel import Bretzel

app = Bretzel(title="Equipment", state_url="sqlite:///state.db")
```

A `redis://` address does the same and lets several processes share it.
This is for Bretzel's own state. Your business data belongs in your
database: see [Databases](/database).

## State in the address

A filter or a sort in a `PageState` is lost when someone copies the link.
Name the fields the address should carry, and turn it on:

```python
from bretzel.state import PageState, field


class Sales(PageState, addressable=True):
    region: str = field(default="all", url="region")
    minimum: int = field(default=0, url="min")
    notes: str = field(default="")
```

Changing `region` now updates the address (`?region=west`), the link can be
shared, and the browser's back button works. `notes` has no `url=`, so it
never goes into the address: what's in an address ends up in browser
history and server logs.

## State that stays in the browser

Some state never needs the server: a panel open or closed, a tab, a local
filter. Put it in a `ClientState`. It lives in the browser, and changing it
costs no request.

```python
from bretzel.state import ClientState, field


class Panel(ClientState, persist="local"):
    open: bool = field(default=False)
```

`persist=` says how long it lasts: `"memory"` (the default) until a reload,
`"session"` until the tab closes, `"local"` until the user clears their
browser. [Redrawing the page](/refresh) shows how the page follows it.
