"""REFERENCE — Config & run.

How the application is configured and how it is launched. The parameters
of ``Bretzel()`` and ``run()`` are read from their signatures when the page
is drawn; what each one does is written here, in ``ABOUT_BRETZEL`` and
``ABOUT_RUN``, and ``test_docs_coverage`` holds both to the signatures.
"""

from bretzel import Bretzel, page
from examples.docs.features.shell import shell
from examples.docs.lib.article import prose
from examples.docs.lib.blocks import signature_table, table

PATH = "/config"

#: What each parameter of ``Bretzel(...)`` does, in the reader's words.
ABOUT_BRETZEL = {
    "title": "The app's name: the browser tab shows it on a page that sets no "
             "title=, and so do the API docs.",
    "description": "The description search engines and link previews show, on a "
                   "page that sets no description=.",
    "theme": "Colors, fonts and the look of each component: see [Theme](/theme).",
    "secret_key": "Signs the sessions, the clicks and the forms; at least 16 "
                  "characters. Without it: BRETZEL_SECRET_KEY, else a key "
                  "generated once in .bretzel/secret_key.",
    "state_url": "Where server state is kept: in memory (None), in a SQLite file "
                 "(sqlite:///state.db) or in Redis (redis://…).",
    "workers": "How many processes app.run() starts. More than one needs a "
               "redis:// state_url.",
    "session_max_age_days": "How long a browser's session lasts, in days.",
    "action_max_age": "Refuse a click on a page drawn more than this many seconds "
                      "ago: the page reloads. None: no limit.",
    "mobile_breakpoint": "Below this width, in CSS pixels, Screen().is_mobile "
                         "is true.",
    "base_path": 'The path the app lives under when it isn\'t at the root of '
                 'its site, like "/tools".',
    "nav_progress": "The thin bar at the top of the screen while a page loads.",
    "offline_indicator": "The sign that shows when the connection to the server "
                         "is lost.",
    "pwa": "A PWA(...) to make the app installable. None: no manifest.",
    "lang": 'The language of the pages ("fr", "pt-BR"): dates, numbers and '
            "Bretzel's own words follow it.",
    "languages": "The languages the app can show, chosen per visitor. Empty: "
                 "one language. See [Languages](/languages).",
    "translations": "Your sentences, and Bretzel's, in each language.",
    "static_dir": "A folder served at /static: images, files to download. It "
                  "must exist.",
    "favicon": "The tab icon: None for Bretzel's, a URL for yours, False for "
               "none.",
    "cors_origins": 'Other sites allowed to call the app from a browser. "*" is '
                    "refused.",
    "trusted_hosts": "The host names the app answers to. Empty: local names in "
                     "dev, any name in prod.",
    "security_headers": "Sends nosniff, Referrer-Policy and X-Frame-Options.",
    "csp": 'The Content Security Policy: False, "report-only" (reports, blocks '
           "nothing) or True.",
    "csp_sources": "The origins your app adds to that policy, by directive "
                   "(font-src, frame-src…).",
    "api_docs": "Serves /docs and /openapi.json for the app's JSON API.",
    "mode": '"dev" or "prod": the defaults of expose_errors, debug and css. '
            "None: BRETZEL_MODE, else prod.",
    "secure_cookies": "Forces the cookies' Secure flag. None: it follows the "
                      "request, https or not.",
    "expose_errors": "Puts an error's detail in the response. None: on in dev, "
                     "off in prod.",
    "debug": "More warnings in the log. None: on in dev, off in prod.",
    "css": 'How the CSS is made: "build" at startup, "browser" in the page, '
           '"auto" for build in prod and browser in dev.',
}

#: What each parameter of ``app.run(...)`` does.
ABOUT_RUN = {
    "host": "The address the server listens on.",
    "port": "The port it listens on.",
    "log_level": "uvicorn's log level.",
    "reload": "Restart the server when a file changes.",
    "target": 'The app as an import string ("main:app"), when run() can\'t '
              "find it by itself.",
    "uvicorn_kwargs": "Any other uvicorn setting, passed as it is.",
}


@page(PATH, layout=shell, title="Configuration · Bretzel docs",
      description="Configure and run a Bretzel app: every Bretzel(...) setting, "
                  "dev and prod modes, the CSS, the security headers and run().")
def config_page() -> None:
    prose(f"""# Configuration

You set everything when you create the app: `Bretzel(...)` takes the settings
below, all by name.

```python
from bretzel import Bretzel

app = Bretzel(title="Equipment")

# The command picks the mode:
#   bretzel dev main:app   -> dev
#   uvicorn main:app       -> prod (the default)
```

## The app

{signature_table(Bretzel.__init__, ABOUT_BRETZEL)}

## Running

`app.run()` starts uvicorn from your own script. `reload=True` restarts it
when a file changes; it is separate from the mode.

{signature_table(Bretzel.run, ABOUT_RUN)}

## What the mode decides

The mode only sets defaults. Each setting below can be given on its own,
whatever the mode.

{table(("Setting", "The question it answers", "dev", "prod"), [
    ("`expose_errors=`", "does an error's detail go into the response?", "`True`", "`False`"),
    ("`debug=`", "should the framework warn about more things?", "`True`", "`False`"),
    ("`css=`", "who compiles the CSS?", "the browser", "the server, at startup"),
    ("(no setting)", "how long the browser keeps the static files", "not at all", "a year"),
])}

So `mode="prod", debug=True` gives a production app that logs more but shows
nothing to visitors, and `mode="dev", expose_errors=False` shows your real
error pages while you develop.

### The CSS

`css="build"` compiles a stylesheet at startup and serves it as a link: the
CSS is there at the first paint. `css="browser"` lets the Tailwind compiler
work inside the page: nothing to install, but the CSS arrives after the first
paint.

To develop with production's CSS, ask for `css="build"`. It needs the compiler
(`pip install 'bretzel[css]'`) and adds a few seconds to each start. Without
it, the app says so and uses the browser compiler.

```python
app = Bretzel(mode="dev", css="build")
```

### What comes from another site

In production, a page loads nothing from another site: htmx, its idiomorph
extension and the Lucide icons ship inside the package, and the app serves
them. In dev, the first start downloads the browser compiler once from
unpkg.com and keeps it in `.bretzel/`. Two things still go out: an icon set
other than Lucide, which the server fetches once from Iconify and keeps, and
the API docs page of `api_docs=True`, which loads Swagger from jsDelivr.

### Cookies and HTTPS

The cookies' `Secure` flag doesn't depend on the mode: it follows the request.
A `Secure` cookie is never sent back over `http://`, so tying it to the mode
would sign out everyone on an app served without HTTPS.

Behind a proxy that handles HTTPS, the app sees the protocol the proxy reports.
uvicorn believes a proxy on the same machine; for one on another machine, give
its address. If the proxy reports nothing, force the flag:

```python
app.run(forwarded_allow_ips="10.0.0.5")

app = Bretzel(secure_cookies=True)
```

## Security headers

Three headers are on by default, because they can't break an app: `nosniff`,
`Referrer-Policy` and `X-Frame-Options`. `security_headers=False` is for an app
whose proxy already sets them.

The Content Security Policy is off by default, because Bretzel can't guess
your app's images, scripts and iframes. Once it's on, Bretzel adds what it
needs itself, and you add yours. Start with `csp="report-only"`: the browser
reports what the policy would block without blocking it, so a missing origin
shows up before it breaks a page.

```python
# 1. Reports only, blocks nothing.
app = Bretzel(csp="report-only")

# 2. Once the reports are clean, turn it on with your origins.
app = Bretzel(csp=True, csp_sources={{
    "img-src": ["https://images.example.com"],
    "frame-src": ["https://www.youtube.com"],
}})
```

""", PATH)
