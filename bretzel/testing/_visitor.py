"""``Visitor`` — a person using the app, without a browser.

It runs in the test's process, on Starlette's ``TestClient``, and plays
the runtime's part of the wire (:mod:`bretzel.testing._page`): it signs
nothing, it sends what the page rendered.
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from collections import deque
from typing import Any
from urllib.parse import urlencode, urlsplit

from bretzel.runtime.protocol import (
    BZ_ATTR_PREFIX,
    BZ_ID_ATTR,
    DATA_SUBSCRIBE_STATE,
    HEADER_PAGE_ID,
    ROUTE_SSE,
    SSE_EVENT_STATE_DIRTY,
)
from bretzel.testing._client import (
    BOUND_DISABLED,
    STORE_PATH,
    evaluate,
    scope_number,
    written_path,
)
from bretzel.testing._dom import (
    Element,
    Text,
    input_type,
    is_hidden_input,
    normalise,
    select,
    visible_text,
)
from bretzel.testing._errors import ClientOnlyGestureError, VisitorError
from bretzel.testing._find import (
    CHECK,
    CLICK,
    FILL,
    SELECT,
    Lookup,
    is_toggle,
    is_typed_field,
    labelled_control,
    locate,
    option_of,
    posts_on,
    scope_of,
    trigger_events,
)
from bretzel.testing._page import (
    ON_CLICK,
    TOAST_ACTION,
    TOAST_DISMISS,
    Page,
    Request,
    bridge_sends,
    closest,
    enclosing_form,
    inherited,
    is_inert,
    js_string,
    own_value_waits,
    signature_of,
    store_path,
)

#: Where the server a visitor runs on is kept: on the app itself, so two
#: visitors of one app share it (its ``AppState``, its broker) without
#: any module-level registry.
_SERVER_ATTR = "_bz_visitor_server"
_HX_REDIRECT = "HX-Redirect"
_HX_LOCATION = "HX-Location"
_HX_REFRESH = "HX-Refresh"
_HX_PUSH_URLS = ("HX-Push-Url", "HX-Replace-Url")
_TEXT_SHOWN = 2_000
#: What a pagination's buttons run (``components/navigation/pagination``).
_GO_TO_PAGE = re.compile(r"setActive\((?:current\(\) ([+-] 1)|range\(\)\[\d+\])\)")
#: How a list that takes several values writes its hidden field.
_JSON_CARRIER = "JSON.stringify("


class _Server:
    """One ``TestClient`` per app — one lifespan, one state backend, one
    broker — whatever the number of visitors on it."""

    def __init__(self, app: Any) -> None:
        try:
            from starlette.testclient import TestClient
        except ImportError as exc:  # httpx missing
            raise ImportError(
                "bretzel.testing.Visitor runs on Starlette's TestClient, which "
                "needs httpx: pip install 'bretzel[testing]'"
            ) from exc
        # A ``Secure`` cookie only travels over https.
        scheme = "https" if app.config.secure_cookies else "http"
        self.client = TestClient(app, base_url=f"{scheme}://testserver")
        self.visitors = 0

    @classmethod
    def of(cls, app: Any) -> _Server:
        server = getattr(app, _SERVER_ATTR, None)
        if server is None:
            server = cls(app)
            setattr(app, _SERVER_ATTR, server)
        if server.visitors == 0:
            server.client.__enter__()
        server.visitors += 1
        return server

    def leave(self, app: Any) -> None:
        self.visitors -= 1
        if self.visitors == 0:
            self.client.__exit__(None, None, None)
            delattr(app, _SERVER_ATTR)


class Visitor:
    """A person using the app, in the test's process, without a browser.

    ::

        from bretzel.testing import Visitor

        def test_add_a_task():
            with Visitor(app) as v:
                v.open("/tasks")
                v.fill("Title", "Buy bread")
                v.click("Add")
                v.should_see("Buy bread")
                v.should_not_see("No task")

    Elements are found as a person finds them: a button by its visible
    text or its ``aria-label``, a field by its label or its placeholder.
    No match, or several, is an error that lists what the page offers;
    ``within="#id"`` narrows a gesture or a check to one part of the page.

    What it does is what the runtime does: the action POST with its
    signature, the form's fields, the client state and the page's zones;
    then the answer — zones swapped in, client state patched, toasts
    shown (a toast stays: the visitor's clock does not run), redirects
    followed. Its session lives in its own cookies. Two visitors of one
    app share its ``AppState``, and one sees the other's changes in its
    real-time zones (the ``state-dirty`` stream, read before each step).

    It runs no JavaScript. A gesture that only runs browser code — a
    ``bz-on:click``, a dialog opened by ``.open()`` — raises
    :class:`ClientOnlyGestureError` rather than pass in silence: check
    that one in a browser (``bretzel probe``). Of the CSS, only
    Tailwind's display classes are read (``hidden``, ``flex``…, as on a
    desktop screen): an element a style sheet hides otherwise still
    counts as shown.
    """

    def __init__(self, app: Any) -> None:
        self._app = app
        self._server: _Server | None = None
        self._cookies: Any = None
        self._page: Page | None = None
        self._stream: Any = None
        self._inbox: deque[str] = deque()

    # ── Lifetime ────────────────────────────────────────────────────
    def __enter__(self) -> Visitor:
        import httpx

        self._server = _Server.of(self._app)
        self._cookies = httpx.Cookies()
        return self

    def __exit__(self, *exc: object) -> None:
        if self._stream is not None:
            self._stream.cancel()
            self._stream = None
        if self._server is not None:
            self._server.leave(self._app)
            self._server = None

    # ── Reading ─────────────────────────────────────────────────────
    @property
    def url(self) -> str:
        """The path in the address bar."""
        return self._current().path

    @property
    def text(self) -> str:
        """The text the page shows, one line per block, toasts included."""
        self._catch_up()
        return visible_text(self._current().doc)

    def should_see(self, text: str, *, within: str | None = None) -> None:
        """Fail unless ``text`` is shown (spaces collapsed, case kept)."""
        shown = self._shown(within)
        if normalise(text) not in normalise(shown):
            raise VisitorError(
                f"{text!r} is not shown on {self._where(within)}. What is shown:\n"
                + _excerpt(shown)
            )

    def should_not_see(self, text: str, *, within: str | None = None) -> None:
        """Fail if ``text`` is shown."""
        shown = self._shown(within)
        if normalise(text) in normalise(shown):
            line = next((ln for ln in shown.splitlines() if normalise(text) in ln), shown)
            raise VisitorError(f"{text!r} is shown on {self._where(within)}, in: {line!r}")

    # ── Gestures ────────────────────────────────────────────────────
    def open(self, path: str) -> None:
        """Type ``path`` in the address bar: a whole new page."""
        self._require()
        self._navigate(path, keep=False)

    def click(self, name: str, *, within: str | None = None) -> None:
        """Click the element whose ``aria-label`` or visible text is ``name``."""
        page = self._current(catch_up=True)
        el = locate(CLICK, page.doc, name, within=within, where=page.path)
        self._press(el, name)

    def fill(self, label: str, text: str, *, within: str | None = None) -> None:
        """Type ``text`` into the field labelled ``label`` (or with that placeholder).

        What the browser does not let in stays out: the text stops at the
        field's ``maxlength``, a number is brought back between its bounds.
        """
        page = self._current(catch_up=True)
        field = locate(FILL, page.doc, label, within=within, where=page.path)
        self._refuse_disabled(field, label)
        if "readonly" in field.attrs:
            raise VisitorError(f"The field {label!r} is read-only.")
        text = _as_the_field_takes_it(field, text)
        if field.tag == "textarea" or field.attrs.get("contenteditable") is not None:
            field.set_children([Text(text)])
        else:
            field.attrs["value"] = text
        self._changed(field, text, ("input", "change"), f"Typing in {label!r}")

    def check(self, label: str, checked: bool = True, *, within: str | None = None) -> None:
        """Tick (or untick, ``checked=False``) the box, switch or radio labelled ``label``."""
        page = self._current(catch_up=True)
        box = locate(CHECK, page.doc, label, within=within, where=page.path)
        self._refuse_disabled(box, label)
        self._toggle(box, checked, label)

    def select(self, label: str, option: str, *, within: str | None = None) -> None:
        """Choose ``option`` (its visible text) in the list labelled ``label``.

        In a list that takes several, it is added to those already chosen.
        """
        page = self._current(catch_up=True)
        chooser = locate(SELECT, page.doc, label, within=within, where=page.path)
        self._refuse_disabled(chooser, label)
        if chooser.tag == "select":
            picked, _ = option_of(chooser, option)
            if "multiple" not in chooser.attrs:
                for other in select(chooser, "option"):
                    other.attrs.pop("selected", None)
            picked.attrs["selected"] = ""
            self._changed(chooser, None, ("input", "change"), f"Choosing in {label!r}")
            return
        root = closest(chooser, lambda a: bool(select(a, "[role=option], input[type=radio]"))) or chooser
        picked, value = option_of(root, option)
        if picked.tag == "input":
            self._toggle(picked, True, option)
            return
        carrier = self._carrier(chooser)
        if carrier is not None and carrier.attrs.get(BZ_ATTR_PREFIX + "value", "").startswith(_JSON_CARRIER):
            chosen = json.loads(carrier.attrs.get("value") or "[]")
            if value in map(js_string, chosen):
                return
            value = [*chosen, value]
        self._changed(chooser, value, ("change",), f"Choosing in {label!r}", carrier_only=True)

    # ── What a gesture does ─────────────────────────────────────────
    def _press(self, el: Element, name: str) -> None:
        page = self._current()
        self._refuse_disabled(el, name)
        if TOAST_DISMISS in el.attrs:
            page.dismiss(el.attrs[TOAST_DISMISS])
            return
        if el.tag == "label":
            control = labelled_control(el, Lookup(page.doc))
            if control is not None and is_toggle(control):
                self._toggle(control, "checked" not in control.attrs, name)
                return
            if control is not None and is_typed_field(control):
                raise ClientOnlyGestureError(
                    f"Clicking the label {name!r} only puts the cursor in its field: "
                    f"nothing goes to the server. Use v.fill({name!r}, ...) to type in it."
                )
        if is_toggle(el) and el.tag == "input":
            self._toggle(el, "checked" not in el.attrs, name)
            return
        posters = self._listeners(el, ("click",))
        if posters:
            self._post_all(posters, el)
            if TOAST_ACTION in el.attrs:
                page.dismiss(el.attrs[TOAST_ACTION])
            return
        form = self._submitted_form(el)
        if form is not None:
            self._submit(form, el, name)
            return
        link = closest(el, lambda a: a.tag == "a" and "href" in a.attrs)
        if link is not None:
            self._follow(link, name)
            return
        client = closest(el, lambda a: ON_CLICK in a.attrs)
        if client is not None:
            if self._turn_page(client, name):
                return
            sent = ("; what it changes may then be sent, by the component's own code"
                    if self._carrier(client) is not None else " and sends nothing to the server")
            raise ClientOnlyGestureError(
                f"Clicking {name!r} only runs browser code "
                f"({ON_CLICK}={_short(client.attrs[ON_CLICK])}){sent}. "
                f"The visitor runs no JavaScript: check this gesture in a "
                f"browser (bretzel probe)."
            )
        other = sorted({e for a in el.ancestors() if "hx-post" in a.attrs for e, _ in trigger_events(a)})
        if other:
            raise ClientOnlyGestureError(
                f"Clicking {name!r} sends nothing: its action listens to "
                f"{', '.join(repr(e) for e in other)}, not to a click. The visitor clicks, "
                f"fills, ticks and chooses; check that event in a browser (bretzel probe)."
            )
        raise ClientOnlyGestureError(
            f"Clicking {name!r} does nothing: it has no server action, no link, no "
            f"form to submit and no client handler ({el.describe()})."
        )

    def _turn_page(self, button: Element, name: str) -> bool:
        """Play a pagination's button; ``False`` when ``button`` is not one."""
        m = _GO_TO_PAGE.fullmatch(button.attrs[ON_CLICK])
        carrier = self._carrier(button) if m else None
        if m is None or carrier is None:
            return False
        shown = normalise(visible_text(button))
        now = int(carrier.attrs.get("value") or 1)
        target = now + int(m[1].replace(" ", "")) if m[1] else int(shown) if shown.isdigit() else 0
        if not 1 <= target <= (scope_number(button, "_total") or 1):
            raise VisitorError(f"{name!r} is disabled: a person cannot use it.")
        if target != now:
            self._changed(button, target, ("change",), f"Clicking {name!r}", carrier_only=True)
        return True

    def _toggle(self, box: Element, want: bool, name: str) -> None:
        page = self._current()
        if box.tag != "input":
            raise ClientOnlyGestureError(
                f"{name!r} ({box.describe()}) is drawn by browser code, not a native "
                f"box: the visitor cannot tick it. Check it in a browser (bretzel probe)."
            )
        if ("checked" in box.attrs) == want:
            return
        radio = input_type(box) == "radio"
        if radio and not want:
            raise VisitorError(f"A radio button ({name!r}) is unticked by ticking another one.")
        if want:
            if radio:
                for other in select(page.doc, "input[type=radio]"):
                    if other.attrs.get("name") == box.attrs.get("name"):
                        other.attrs.pop("checked", None)
            box.attrs["checked"] = ""
        else:
            box.attrs.pop("checked", None)
        value = box.attrs.get("value", "") if radio else want
        self._changed(box, value, ("click", "input", "change"), f"Ticking {name!r}")

    def _changed(self, control: Element, value: Any, events: tuple[str, ...], what: str,
                 *, carrier_only: bool = False) -> None:
        """A control's value changed: write where it is bound, then fire.

        Where the value goes, in the order the page wires it: the client
        store (``bz-model="$bz.state…"``); a hidden carrier its component's
        own code fills (a number field, a list, a radio group — the
        visitor writes it for that code, the one thing of the browser it
        stands in for); the actions that listen to the control's events.
        """
        page = self._current()
        path = store_path(control)
        if path is not None:
            page.store[path] = value
        posters = [] if carrier_only else self._listeners(control, events)
        carrier = None if (path or control in posters) else self._carrier(control)
        if carrier is not None and value is not None:
            carrier.attrs["value"] = js_string(value)
            path = written_path(carrier)
            if path is not None:
                page.store[path] = value
            if "hx-post" in carrier.attrs and not own_value_waits(carrier):
                posters = [carrier]
            posters += [p for p in self._listeners(control, ("change",)) if p not in posters]
        if posters:
            self._post_all(posters, carrier or control)
            return
        if path or enclosing_form(control) is not None:
            return
        raise ClientOnlyGestureError(
            f"{what} sends nothing to the server: no action listens to it, it is in "
            f"no form and bound to no state ({control.describe()}). If browser code "
            f"uses it, check it in a browser (bretzel probe)."
        )

    def _carrier(self, control: Element) -> Element | None:
        """The hidden field the control's component posts its value through."""
        root = closest(control, lambda a: BZ_ID_ATTR in a.attrs)
        if root is None:
            return None
        hidden = [i for i in root.iter() if is_hidden_input(i) and i.attrs.get("name")]
        return hidden[0] if len(hidden) == 1 else None

    def _listeners(self, el: Element, events: tuple[str, ...]) -> list[Element]:
        """The elements whose ``hx-post`` these events fired on ``el``
        reach — ``el`` and its ancestors (events bubble), and the
        carriers listening ``from:`` one of them — minus those the
        bridge holds back (inert, waiting for their form, unsigned)."""
        chain = [a for a in el.ancestors() if a.tag != "#document"]
        ids = {a.id for a in chain if a.id}
        out: list[Element] = [a for a in chain if posts_on(a, *events)]
        for carrier in select(self._current().doc, "[hx-post][hx-trigger]"):
            if any(e in events and src in ids for e, src in trigger_events(carrier)):
                out.append(carrier)
        return [p for p in dict.fromkeys(out) if bridge_sends(p)]

    def _submitted_form(self, el: Element) -> Element | None:
        button = closest(el, lambda a: a.tag in ("button", "input"))
        if button is None:
            return None
        kind = button.attrs.get("type", "submit" if button.tag == "button" else "text").lower()
        if kind != "submit":
            return None
        owner = button.attrs.get("form")
        if owner:
            return self._current().doc.find_id(owner)
        return enclosing_form(button)

    def _submit(self, form: Element, submitter: Element, name: str) -> None:
        if "hx-post" not in form.attrs:
            raise VisitorError(
                f"Clicking {name!r} submits a plain HTML form ({form.describe()}), "
                f"which the visitor does not send. A ui.form(on_submit=...) posts its action."
            )
        if is_inert(form) or signature_of(form) is None:
            raise ClientOnlyGestureError(f"The form {name!r} submits is inert or unsigned: nothing is sent.")
        page = self._current()
        self._exchange(page.request_for(form, form, submitter=submitter))

    def _follow(self, link: Element, name: str) -> None:
        href = link.attrs["href"]
        target = urlsplit(self._current().absolute(href))
        if href.startswith("#") or href.startswith("javascript:"):
            raise ClientOnlyGestureError(f"The link {name!r} ({href}) stays in the page: nothing is loaded.")
        if target.netloc != "testserver":
            raise VisitorError(f"The link {name!r} leaves the app ({href}).")
        boosted = closest(link, lambda a: a.attrs.get("hx-boost") in ("true", "false"))
        keep = boosted is not None and boosted.attrs["hx-boost"] == "true" and "download" not in link.attrs
        self._navigate(target.path + (f"?{target.query}" if target.query else ""), keep=keep)

    def _refuse_disabled(self, el: Element, name: str) -> None:
        for a in el.ancestors():
            if a.tag not in ("button", "input", "select", "textarea", "fieldset"):
                continue
            disabled = "disabled" in a.attrs
            bound = a.attrs.get(BOUND_DISABLED, "")
            if STORE_PATH.search(bound):  # bound to a ClientState: the browser decides
                try:
                    disabled = bool(evaluate(bound, self._current().store))
                except ValueError:
                    raise ClientOnlyGestureError(
                        f"Whether {name!r} is disabled is computed in the browser "
                        f"({_short(bound)}), by code the visitor does not run: check "
                        f"this gesture in a browser (bretzel probe)."
                    ) from None
            if disabled:
                raise VisitorError(f"{name!r} is disabled: a person cannot use it.")

    # ── The wire ────────────────────────────────────────────────────
    def _post_all(self, posters: list[Element], event_target: Element) -> None:
        for poster in posters:
            page = self._current()
            if not page.doc.contains(poster):
                continue  # an earlier answer took it away: the bridge drops it
            self._exchange(page.request_for(poster, event_target if poster.contains(event_target)
                                            or event_target.contains(poster) else poster))

    def _exchange(self, request: Request, *, swap: bool = True) -> None:
        """Send one request and take its answer in, as htmx and the bridge do."""
        page = self._current()
        response = self._send(request.method, request.url, data=request.data,
                              headers=request.headers,
                              multipart=inherited(request.source, "hx-encoding")[0] == "multipart/form-data")
        headers = response.headers
        if headers.get(_HX_REDIRECT):
            self._navigate(headers[_HX_REDIRECT], keep=False)
            return
        if headers.get(_HX_REFRESH) == "true":
            self._navigate(page.path, keep=False)
            return
        if headers.get(HEADER_PAGE_ID):
            page.page_id = headers[HEADER_PAGE_ID]
        location = headers.get(_HX_LOCATION)
        if location:
            page.apply(response.text, None, swap=False)
            path = json.loads(location).get("path", "") if location.startswith("{") else location
            self._navigate(path, keep=True)
            return
        if response.status_code >= 400:
            page.apply_error_body(response.status_code, response.text)
            return
        page.apply(response.text, request.source, swap=swap)
        for name in _HX_PUSH_URLS:
            pushed = headers.get(name)
            if pushed and pushed != "false":
                page.url = pushed

    def _navigate(self, path: str, *, keep: bool) -> None:
        response = self._send("GET", path)
        if response.status_code >= 400:
            raise VisitorError(
                f"Opening {path} answered {response.status_code}:\n{_excerpt(response.text)}"
            )
        if "html" not in response.headers.get("content-type", ""):
            raise VisitorError(f"{path} is not a page ({response.headers.get('content-type')}).")
        kept = self._page if keep else None
        tab = kept.tab if kept is not None else uuid.uuid4().hex
        self._page = Page.load(response.text, str(response.url), tab, kept=kept)
        self._open_stream()

    def _send(self, method: str, url: str, *, data: list[tuple[str, str]] | None = None,
              headers: dict[str, str] | None = None, multipart: bool = False) -> Any:
        assert self._server is not None
        client = self._server.client
        client.cookies = self._cookies
        kwargs: dict[str, Any] = {"headers": dict(headers or {})}
        if method == "POST":
            if multipart:
                kwargs["files"] = [(k, (None, v)) for k, v in data or []] or None
            else:
                kwargs["content"] = urlencode(data or [])
                kwargs["headers"]["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            return client.request(method, url, **kwargs)
        finally:
            self._cookies = type(self._cookies)(client.cookies)

    # ── Real time ───────────────────────────────────────────────────
    def _open_stream(self) -> None:
        """The page's ``EventSource``: opened once a page follows a state,
        read before each step (:meth:`_catch_up`)."""
        page = self._current()
        if self._stream is not None or not select(page.doc, f"[{DATA_SUBSCRIBE_STATE}]"):
            return
        assert self._server is not None
        portal = self._server.client.portal
        base = self._server.client.base_url
        cookie = "; ".join(f"{name}={value}" for name, value in self._cookies.items())
        scope = {
            "type": "http", "http_version": "1.1", "method": "GET", "scheme": base.scheme,
            "path": ROUTE_SSE, "raw_path": ROUTE_SSE.encode(), "root_path": "",
            "query_string": b"", "server": (base.host, 443 if base.scheme == "https" else 80), "client": ("testclient", 50000),
            "headers": [(b"host", b"testserver"), (b"accept", b"text/event-stream"),
                        (b"cookie", cookie.encode("latin-1"))],
            "extensions": {}, "state": dict(getattr(self._server.client, "app_state", {}) or {}),
        }
        self._stream = portal.start_task_soon(_listen, self._app, scope, self._inbox)

    def _catch_up(self) -> None:
        """Take in what the stream brought: each ``state-dirty`` refetches
        the zones that follow that state, as the runtime's ``onDirty``."""
        if self._stream is None or self._server is None:
            return
        self._server.client.portal.call(_let_run)
        chunks = "".join(self._inbox.popleft() for _ in range(len(self._inbox)))
        for block in chunks.split("\n\n"):
            lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
            if lines.get("event") != SSE_EVENT_STATE_DIRTY:
                continue
            qualname, _, tab = lines.get("data", "").partition(" ")
            page = self._current()
            if tab and tab == page.tab:
                continue  # its own echo: the answer already brought its zones
            for request in page.refetch_requests(qualname):
                self._exchange(request, swap=False)

    # ── Helpers ─────────────────────────────────────────────────────
    def _require(self) -> None:
        if self._server is None:
            raise VisitorError("A Visitor is used inside `with Visitor(app) as v:`.")

    def _current(self, *, catch_up: bool = False) -> Page:
        self._require()
        if self._page is None:
            raise VisitorError("No page yet: start with v.open(\"/path\").")
        if catch_up:
            self._catch_up()
        return self._page

    def _shown(self, within: str | None) -> str:
        self._catch_up()
        page = self._current()
        return visible_text(scope_of(page.doc, within, page.path))

    def _where(self, within: str | None) -> str:
        path = self._current().path
        return path + (f" within {within!r}" if within else "")


async def _listen(app: Any, scope: dict[str, Any], inbox: deque[str]) -> None:
    """Hold one SSE request open on ``app``, its body chunks into ``inbox``."""
    never = asyncio.Event()

    async def receive() -> dict[str, Any]:
        await never.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.body":
            inbox.append(message.get("body", b"").decode("utf-8", "replace"))

    await app(scope, receive, send)


async def _let_run() -> None:
    """A few turns of the app's loop: a signal already queued reaches the stream."""
    for _ in range(5):
        await asyncio.sleep(0)


def _as_the_field_takes_it(field: Element, text: str) -> str:
    """``text`` once typed: cut at ``maxlength``, a number between the
    ``min`` and the ``max`` of its ``ui.number_input``."""
    if field.attrs.get("maxlength", "").isdigit():
        text = text[:int(field.attrs["maxlength"])]
    low, high = scope_number(field, "_min"), scope_number(field, "_max")
    if low is None and high is None:
        return text
    try:
        typed = float(text)
    except ValueError:
        return text
    kept = min(max(typed, typed if low is None else low), typed if high is None else high)
    return text if kept == typed else js_string(kept)


def _excerpt(text: str) -> str:
    return text if len(text) <= _TEXT_SHOWN else text[:_TEXT_SHOWN] + f"\n… ({len(text) - _TEXT_SHOWN} more characters)"


def _short(code: str) -> str:
    return repr(code if len(code) <= 60 else code[:57] + "...")
