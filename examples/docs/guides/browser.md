# Browser features

Some things only exist on the person's machine: the clipboard, the
printer, the full screen, the share menu of a phone. Bretzel reaches them
without you writing JavaScript. This page also covers files to download
and installing the app like a desktop program.

## Copy, print, full screen, share

These functions return a small instruction for the browser. Give it to an
`on_click`: it runs on the person's machine, with no request.

```python
import bretzel
from bretzel import ui

API_KEY = "k-3f9a-77c2"

ui.button("Copy the key", on_click=bretzel.copy(API_KEY))
ui.button("Print", on_click=bretzel.print_page())
ui.button("Full screen", on_click=bretzel.fullscreen())
ui.button("Share this page", on_click=bretzel.share())
ui.button("Vibrate", on_click=bretzel.vibrate([50, 30, 50]))
```

- `copy` works even on a plain `http://` address inside a company
  network, where the browser's clipboard API is switched off.
- `share` opens the phone's share menu. Desktop browsers mostly don't have
  one, so there it copies the link instead.
- None of them shows a message. Add a `ui.notification` or change a label
  if the person should see that something happened.

## A file to download

`@download` gives a function an address that returns a file instead of a
page. Link to it like any page:

```python
from bretzel import download, ui


@download("/customers.csv")
def customers_csv() -> list[dict]:
    return [{"name": "Ana", "city": "Lyon"}, {"name": "Paul", "city": "Lille"}]


ui.link("Export the customers", href="/customers.csv")
```

What the function returns decides the file:

- a list of dicts becomes a CSV, with a header row taken from the keys,
  that Excel opens with the right accents;
- a `str` is sent as text, and `bytes` as they are, for a PDF or a zip;
- a Starlette `Response` is sent untouched, for anything else.

Like a page, a download is found by `app.include`: pass it the function,
or the module it sits in, or its address answers 404. It goes through the
same checks as a page, so if your pages need sign-in, so do your files.

For a printable page rather than a file, `@page(..., paper="A4")` prints
on an A4 sheet with no browser margins.

## Installing the app

```python
from bretzel import PWA, Bretzel

app = Bretzel(
    title="Equipment",
    pwa=PWA(name="Equipment", icon="/static/logo.png", theme_color="#0f172a"),
)
```

With a `PWA`, the browser can install the app: it gets an icon in the
Start menu or on the phone's home screen, and opens in its own window. It
doesn't make the app work offline.

## Not there yet

Location, camera, notifications and offline storage aren't supported:
they need the person's permission first, and Bretzel doesn't handle that
yet.
