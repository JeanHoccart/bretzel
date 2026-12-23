# Testing

Three tools, from the fastest to the slowest: `bretzel check` reads your
code, a `Visitor` uses your app in a test, and `bretzel probe` opens it in
a real browser.

## bretzel check

```
bretzel check .
```

It reads your files without running them, and reports the mistakes
Python lets through but Bretzel would trip on: a parameter a component
doesn't have, a lambda given to `on_click`, a `Topic` that is read but
never written, a color the theme doesn't have, a button with no name
for a screen reader, and about thirty more. Each finding says the file,
the line, and what to write instead.

When you mean what a rule refuses, say so on the line, with the reason:

```python
from bretzel import ui

ui.html(page_markdown)  # bretzel: allow non-literal-html, rendered by our own Markdown
```

`bretzel check --deep main:app` also starts the app and checks its
pages and features against each other.

## A Visitor

A `Visitor` is a person using your app, inside the test, without a
browser. It opens pages, fills fields, clicks, and reads what's on the
screen. Install it once with `python -m pip install "bretzel[testing]" pytest`.

```python
from bretzel.testing import Visitor
from shop import app


def test_a_customer_can_be_added():
    with Visitor(app) as visitor:
        visitor.open("/customers")
        visitor.fill("Name", "Ada Lovelace")
        visitor.click("Add")
        visitor.should_see("Ada Lovelace")
        visitor.should_not_see("No customer yet")
```

It finds things the way a person does: a button by its text or its
`aria-label`, a field by its label or its placeholder. When nothing
matches, or several things do, the error lists what the page offers.
`within="#orders"` narrows a step to one part of the page.

- `open`, `click`, `fill`, `check` (a box or a switch), `select` (an
  option in a list; one more in a list that takes several), `should_see`,
  `should_not_see`.
- Two visitors are two people with their own sessions. When one changes
  shared data, the other sees it, as in the [tutorial](/tutorial).
- It doesn't run JavaScript. A step that only happens in the browser,
  like opening a dialog with `.open()`, raises an error instead of
  passing quietly: check those with `bretzel probe`.

Point the app at a test database in your fixtures. The tutorial's test
runs in a temporary folder, so it gets a fresh SQLite file each time.

## bretzel probe

```
python -m pip install "bretzel[probe]"
python -m playwright install chromium
bretzel probe main:app --route / --route /customers
```

It starts the app, opens each page in Chromium, light and dark, at two
laptop sizes (1280×700, then 1366×640), and prints one verdict: text that overflows,
a keyboard order that jumps around, JavaScript errors, failed requests.
It saves a screenshot of each page, so you can look at what was checked.

- `--windows 2` opens two separate sessions, to see one follow the other.
- `--size 1280x640` checks a smaller laptop screen.
- `--login ana` signs in first, for pages behind a sign-in.

It's slower than the other two, so run it before you ship rather than on
every change.
