# Sign-in

Bretzel keeps track of who is signed in: the signed cookie, its expiry, and
the sign-in flow with Google, Microsoft or any OpenID provider. Deciding
who may come in is up to you: your accounts, your passwords, your rules.

## The four functions

```python
from bretzel import auth

auth.login("ana@example.com")   # after you checked the proof
auth.user_id()                  # "ana@example.com", or None
auth.is_authenticated()         # True or False
auth.logout()
```

`auth.login` takes any string that identifies the person in your app: an
email, an id from your table. It doesn't check anything; call it once you
have.

## With a password

You keep the accounts and the password check. The recipe [Sign in with a
password](/recipes/password-login) is a complete app: a form, a salted
hash compared in constant time, a page only signed-in people see, and
sign-out.

To protect a page, check at the top and send strangers to the sign-in
page:

```python
from bretzel import auth, page, redirect, ui


@page("/account")
def account() -> None:
    if not auth.is_authenticated():
        redirect("/login")
        return
    ui.text(f"Signed in as {auth.user_id()}.")
```

### Every page at once

Most internal tools are for signed-in people only. Rather than a check at
the top of each page, put one in front of the whole app. It has to let
through the sign-in page, the action its form sends, and the addresses
Bretzel serves on its own (`app.public_paths`), or the sign-in button
would be blocked too:

```python
from bretzel import Bretzel, auth
from bretzel.server import action_path, redirect_response

from accounts import sign_in  # the function your sign-in form calls

app = Bretzel(title="Equipment")


@app.middleware
async def require_login(request, call_next):
    public = {"/login", action_path(sign_in), *app.public_paths}
    if request.url.path in public or auth.user_id(request):
        return await call_next(request)
    return redirect_response(request, "/login")
```

## With Google, Microsoft or another provider

Declare a door, Bretzel's word for one way in. Bretzel adds its address
(`/auth/google` here), sends the person to the provider, checks the answer
and sets the cookie. The provider brings the person back to
`/auth/google/callback`: that is the address to register in the Google or
Microsoft console, with your site in front, such as
`https://equipment.example.com/auth/google/callback`. Your
function decides whether that person may come in: return the identifier
to keep, or `None` to refuse.

```python
import os

from bretzel import auth, oauth, ui


@auth.door(oauth.OIDC(
    name="google",
    issuer="https://accounts.google.com",
    client_id=os.environ["GOOGLE_CLIENT_ID"],
    client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
))
def let_in(profile) -> str | None:
    if not profile.email.endswith("@example.com"):
        return None
    return profile.email


ui.button("Sign in with Google", href="/auth/google")
```

Without that check, anyone with a Google account could sign in. With
`oauth.OIDC`, the email is only filled in when the provider says it has
verified it. Several doors can share one function, which is how you accept
both Google and Microsoft.

`oauth.OAuth2` covers providers that don't speak OpenID, with their three
addresses written out. It takes the email as the provider sends it,
without any proof that it was verified: before letting someone in on their
email, check what that provider promises, or decide on `profile.subject`,
the id the provider gives that person.

## Other ways in

`@auth.source` reads an identity from somewhere else on each request, such
as an API token or a header set by a trusted proxy in front of the app:

```python
from bretzel import auth

TOKENS = {"k-3f9a": "reporting-bot"}


@auth.source
def from_token(request) -> str | None:
    return TOKENS.get(request.headers.get("x-api-key", ""))
```

Doors and sources are found the way pages are, by `app.include`. One left
out does nothing: `/auth/google` answers 404, or the token is never read.

## Data for each person

A `UserState` belongs to the signed-in person and follows them from one
device to another. It's the only kind of state that needs sign-in.

```python
from bretzel.state import UserState, field


class Preferences(UserState):
    theme: str = field(default="light")
```

## What isn't included

No ready-made sign-in page, no password storage, no roles or permissions,
no SAML. Those depend on your company's rules, so they stay in your code.
