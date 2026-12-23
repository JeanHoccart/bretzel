# Getting started

Bretzel is a Python web framework for the small apps you build at work: a
tracker, a form, a dashboard for your team. You write Python. Bretzel draws
the page, sends each click back to one of your functions, and keeps every
open screen up to date. You don't write JavaScript, and there is nothing to
install with npm.

It's an early alpha, made by one person, and the API can still change.

## Install

You need Python 3.12 or newer.

```
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS, Linux
python -m pip install bretzel
```

## A first app

Save this as `groceries.py`. It's the small app shown on [bretzel-py.dev](https://bretzel-py.dev).

```python
{{tutorial/groceries.py}}
```

Then run it:

```
bretzel dev groceries:app
```

Open http://127.0.0.1:8000 in two windows. Add something in one, and it
shows up in the other.

## What you just wrote

- `Groceries` holds the list. It's an `AppState`: one list on the server,
  the same for everyone who opens the page.
- `New` holds what you type. It's a `PageState`, so each open page has its
  own.
- `add` runs on the server when the form is sent. `Groceries.lock()` makes
  sure that two people adding at the same moment both keep their item.
- `shopping_list` is `@refreshable`. When something it read changes,
  Bretzel draws it again, in every window that shows it.
- `@page("/")` gives the page its address, and `app.include(home)` adds it
  to the app.

`bretzel dev` restarts the app each time you save a file. Change the
heading, save, and look.

## Where to go next

- **[Build a real tool](/tutorial).** The tutorial makes a small equipment
  tracker, with a database and a test, and puts it online.
- **[Recipes](/recipes).** Six complete apps for common requests, like a
  sign-in page, or screens on top of an existing FastAPI app.
- **[With an AI agent](/mockup).** Ask for a screen, check it on
  screenshots, then let the agent wire it.
