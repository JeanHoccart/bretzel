# Security

In a typical web app, each button calls an address anyone can write to, and
every one of those addresses has to check the same things. In a Bretzel app
there is no address to write, so the framework makes those checks. This page
says what it does for you, and what stays your job.

## What the framework does

**Clicks are signed.** A button is a Python function and its arguments:

```python
from functools import partial

from bretzel import ui


def delete_invoice(number: str) -> None:
    ui.notification(f"Invoice {number} deleted")


ui.icon_button("trash-2", tooltip="Delete", on_click=partial(delete_invoice, "F-2041"))
```

When the page is drawn, the function and its arguments are signed for the
session that sees it. Change the invoice number in the request, or send it from
another session, and the answer is a 403. The arguments are signed, not
hidden: anyone can read them in the page, so never put a secret there.

**Forged requests are refused.** Every other request that writes needs a token
tied to the session. The page sends it by itself, and there is no switch to
turn it off.

**Text stays text.** A string you give a component is never run as code.
`ui.html` and `ui.markdown` keep a list of safe tags and drop the rest, and
`javascript:` links are removed.

**A check in a layout always runs.** Bretzel often redraws one part of a page.
An `abort(403)` or a `redirect()` written in a layout still runs then.

## What stays your job

**Who may do what.** A signature proves the app showed that button to that
person. It doesn't prove they still have the right to press it. A function that
changes a record checks it:

```python
from bretzel import abort, auth

OWNERS = {"F-2041": "ada"}


def delete_invoice(number: str) -> None:
    if OWNERS.get(number) != auth.user_id():
        abort(403)
    del OWNERS[number]
```

`Bretzel(action_max_age=3600)` also refuses a click on a page drawn more than an
hour ago. See [Sign-in](/auth) for who is signed in.

**Your queries.** Pass values as parameters, never inside the SQL text. See
[Databases](/database).

**A content policy, if you want one.** It tells the browser to run only the
scripts your app expects. It is off by default, because only you know what your
app loads from elsewhere. Start with `csp="report-only"`, read the browser's
console, add what is missing to `csp_sources=`, then switch to `csp=True`. It
keeps `'unsafe-eval'`, which Bretzel's own script needs.

## What to know before you rely on it

Bretzel is an alpha, and nobody outside the project has audited its security.
For an app open to the internet, put it behind a proxy with HTTPS
([Putting it online](/deploy)) and declare its name with `trusted_hosts=`.
