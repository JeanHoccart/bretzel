# Tutorial: an equipment tracker

Most teams share a few things: a projector, a camera, a laptop for visitors.
In this tutorial you build the page that says who has what. It takes five
steps and one file, `loans.py`.

1. Draw the screen on made-up data.
2. Read the data from a database.
3. Let people take things and give them back.
4. Test it.
5. Put it online.

## 1. Draw the screen

Start with made-up data. You see the screen before any real logic exists,
and changing it costs nothing yet. Save this as `loans.py`:

```python
{{tutorial/step1.py}}
```

```
bretzel dev loans:app
```

`ui.table` draws one row per dict. Each `ui.column` takes a key from the
dict. `render=` lets a column show something other than plain text: here,
the holder becomes a colored badge.

## 2. Read from a database

Now the data comes from SQLite, which ships with Python. Add `connect` and
`create_table`, and change the body of `equipment`. The page itself doesn't
change: it still calls `equipment()` and gets a list of dicts.

```python
import sqlite3


{{tutorial/step2.py#database}}
```

And at the bottom, before the app:

```python
create_table()
```

At work you may have Postgres or SQL Server instead. Bretzel has no
database layer of its own, so use the one you know. As long as
`equipment()` returns a list of dicts, the rest of the file stays the same.
[Databases](/database) says more.

## 3. Take and give back

Here is the whole file once people can take things. The new parts are
`Me`, the `LOANS` topic, the functions `take` and `give_back`, the `action`
column and the name picker.

```python
{{tutorial/loans.py}}
```

Open the app in a normal window and in a private one (or in another
browser), pick a different name in each, and take the projector in one. The
other window shows it right away.

What makes that work:

- `Me` is a `SessionState`. It remembers each person's name, one per
  browser. Until you add sign-in, people pick their name from the list.
- `take` and `give_back` run on the server when a button is clicked.
  `partial(take, row["id"])` tells the button which row it belongs to. A
  lambda wouldn't work: Bretzel must find the function again by its name
  when the click comes back, and a lambda has none.
- Bretzel can't see a database change by itself. `Topic("loans")` names the
  data, `@writes(LOANS)` marks the functions that change it, and
  `@reads(LOANS)` the one that reads it. After a write, every refreshable
  zone that called the reader is drawn again, in every open window.
- That's why the table now sits in `equipment_table`, which is
  `@refreshable`. It also reads `Me`, so it's drawn again when you pick
  your name, and the Take buttons come alive.
- The four Take buttons look the same. Their `aria-label` tells a screen
  reader which is which, and the test in the next step uses it too.

## 4. Test it

Install the test tools once:

```
python -m pip install "bretzel[testing]" pytest
```

Save this as `test_loans.py`, next to `loans.py`:

```python
import loans

from bretzel.testing import Visitor


def test_a_loan_shows_on_every_screen(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    loans.create_table()
    with Visitor(loans.app) as ana, Visitor(loans.app) as paul:
        ana.open("/")
        paul.open("/")
        ana.select("You are", "Ana")
        ana.click("Take the Projector")
        paul.should_see("With Ana")
        paul.click("Give back the Projector")
        ana.should_not_see("With Ana")
```

Run it with `pytest`, from the folder of `loans.py`.

A `Visitor` uses the app the way a person does: it opens the page, picks,
clicks and reads, without a browser. Two visitors are two people, each with
their own session, so the test checks that Paul sees what Ana did. The test
runs in a temporary folder, on a fresh `loans.db`, so your own data stays
untouched. [Testing](/testing) shows the other tools.

## 5. Put it online

On a machine your colleagues can reach, such as a small server at work:

```
python -m pip install "bretzel[css]"
uvicorn loans:app --host 0.0.0.0 --port 8000
```

- Started with `uvicorn` instead of `bretzel dev`, the app runs in
  production mode. Error details stay out of the page, and the CSS is
  compiled once at startup. `bretzel[css]` installs the compiler for that.
- The first start writes a secret key to `.bretzel/secret_key` and keeps it
  across restarts. Don't commit it.
- Your data is `loans.db`, next to the app. Back it up like any other file.

[Putting it online](/deploy) covers HTTPS, several machines and keeping the
app running.

## Where to go next

- **[Sign-in](/auth).** So that people stop picking their name. The recipe
  [Sign in with a password](/recipes/password-login) is a complete example.
- **[Forms](/forms) and [lists](/lists).** Checking what people type, and
  tables that sort, filter and page through thousands of rows.
- **[Recipes](/recipes).** Six complete apps, each with why it works.
