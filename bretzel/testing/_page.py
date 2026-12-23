"""One loaded page, and the two halves of the wire the runtime owns.

**Out** (:meth:`Page.request_for`) — what htmx and ``bridge.js`` put on
an action POST: the values htmx gathers (the enclosing form, the element
itself, ``hx-include``, ``hx-vals``), the client store snapshot the bridge
injects (``injectParameters``), the protocol headers, the zones the page
holds, and the gesture's signature read off its ``data-bz-sig`` carrier.

**In** (:meth:`Page.apply`) — what htmx and the bridge do with the answer:
out-of-band swaps by id, the main body into its target (the ``#bz-sink``),
then every ``<bz-patch>``: store values, ``_notifications`` into the
toaster, ``_error``.

One deliberate difference: the zones are presented **without their
fingerprint** (``X-Bretzel-Zones`` carries ``id~proof`` only). The
protocol's rule for a fingerprint it does not hold is to ship the zone
whole (``protocol.HEADER_ZONES``), so the visitor never has to apply a
patch by position — what it shows is the server's render, whole.

The toaster is the one client widget the visitor draws itself: a toast is
the answer a person reads after a click, so it lands in the page as text
(its title, message, action button and dismiss button), and it stays —
the visitor's clock does not run, as a test takes less than a toast's
four seconds.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit

from bretzel.render import DEFAULT_TEXTS
from bretzel.runtime.protocol import (
    BZ_ID_ATTR,
    BZ_MODEL_PREFIX,
    BZ_ON_PREFIX,
    DATA_BZ_OWN_VALUE,
    DATA_BZ_SIG,
    DATA_BZ_TS,
    DATA_SUBSCRIBE_STATE,
    DATA_SUBSCRIBE_URL,
    DATA_ZONE,
    DATA_ZONE_PROOF,
    ENVELOPE_TAG_NAME,
    HEADER_BZ_SIG,
    HEADER_BZ_TS,
    HEADER_CSRF,
    HEADER_PAGE_ID,
    HEADER_PROTOCOL,
    HEADER_TAB,
    HEADER_ZONES,
    PATCH_TAG_NAME,
    PROTOCOL_VERSION,
    SINK_ELEMENT_ID,
)
from bretzel.testing._client import STORE_PATH
from bretzel.testing._dom import Element, Text, matches, normalise, parse, select, split_top
from bretzel.testing._errors import VisitorError

#: htmx's own request headers (not Bretzel's wire: they are htmx's names).
_HX_REQUEST = "HX-Request"
_HX_TRIGGER = "HX-Trigger"
_HX_TRIGGER_NAME = "HX-Trigger-Name"
_HX_TARGET = "HX-Target"
_HX_CURRENT_URL = "HX-Current-URL"

#: The only JavaScript an ``hx-vals`` written by the framework holds
#: (``force_boolean_form_vals``): the box's live ``checked``.
_JS_TARGET = re.compile(r"\bevent\.target\.(checked|value)\b")
#: A ``<bz-patch>`` read out of an error body htmx does not swap.
_PATCH_IN_TEXT = re.compile(rf"<{PATCH_TAG_NAME}>([\s\S]*?)</{PATCH_TAG_NAME}>")
#: A field's form value is taken from these tags (htmx's ``INPUT_SELECTOR``).
_FIELD_TAGS = frozenset({"input", "select", "textarea"})
#: A client handler on click — what the visitor cannot run.
ON_CLICK = BZ_ON_PREFIX + "click"
#: The visitor's own marks on the toasts it draws. Not ``data-*``: they
#: live in the visitor's copy of the page only, which no runtime reads.
TOAST_ACTION = "visitor-toast"
TOAST_DISMISS = "visitor-dismiss"
_TOASTER = "visitor-toaster"


def js_string(value: Any) -> str:
    """``value`` as a form field, the way the bridge writes it
    (``wireValue``, then ``FormData.append``): a composite as JSON, a
    scalar as JavaScript would print it."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def field_pairs(el: Element) -> list[tuple[str, str]]:
    """What one field adds to a request (htmx's ``processInputValue``)."""
    name = el.attrs.get("name")
    if el.tag not in _FIELD_TAGS or not name or "disabled" in el.attrs:
        return []
    if any(a.tag == "fieldset" and "disabled" in a.attrs for a in el.ancestors()):
        return []
    kind = el.attrs.get("type", "text").lower()
    if el.tag == "input":
        if kind in ("button", "submit", "file"):
            return []
        if kind in ("checkbox", "radio"):
            return [(name, el.attrs.get("value", "on"))] if "checked" in el.attrs else []
        return [(name, el.attrs.get("value", ""))]
    if el.tag == "textarea":
        return [(name, el.raw_text())]
    options = select(el, "option")
    chosen = [o for o in options if "selected" in o.attrs] or options[:1]
    if "multiple" not in el.attrs:
        chosen = chosen[:1]
    return [(name, o.attrs.get("value", normalise(o.raw_text()))) for o in chosen]


def form_fields(form: Element, doc: Element) -> list[Element]:
    """A form's fields: those inside it and those naming it by ``form=``."""
    inside = [el for el in form.iter() if el.tag in _FIELD_TAGS]
    named = [el for el in doc.iter() if form.id and el.attrs.get("form") == form.id
             and el.tag in _FIELD_TAGS and not form.contains(el)]
    return inside + named


def closest(el: Element, test) -> Element | None:
    return next((a for a in el.ancestors() if a.tag != "#document" and test(a)), None)


def enclosing_form(el: Element) -> Element | None:
    return closest(el, lambda a: a.tag == "form")


def signature_of(el: Element) -> Element | None:
    """The closest element carrying the action's ``data-bz-sig``."""
    return closest(el, lambda a: DATA_BZ_SIG in a.attrs)


def bridge_sends(poster: Element) -> bool:
    """Whether the bridge lets ``poster``'s POST go: not inert, not
    waiting for its form, signed (an unsigned POST is dropped)."""
    return not is_inert(poster) and not own_value_waits(poster) and signature_of(poster) is not None


def inherited(el: Element, name: str) -> tuple[str | None, Element | None]:
    """An htmx attribute read by inheritance: its value and its holder."""
    holder = closest(el, lambda a: name in a.attrs)
    return (holder.attrs[name], holder) if holder is not None else (None, None)


def merged_json(el: Element, name: str, event_target: Element) -> dict[str, Any]:
    """``hx-vals`` / ``hx-headers`` merged up the tree, the closest winning."""
    out: dict[str, Any] = {}
    for holder in reversed([a for a in el.ancestors() if name in a.attrs]):
        out.update(_read_vals(holder.attrs[name], event_target))
    return out


def _read_vals(text: str, event_target: Element) -> dict[str, Any]:
    body = text.strip()
    for prefix in ("js:", "javascript:"):
        if body.startswith(prefix):
            body = _JS_TARGET.sub(lambda m: _target_value(event_target, m[1]), body[len(prefix):])
            break
    try:
        value = json.loads(body)
    except ValueError:
        raise VisitorError(
            f"hx-vals={text!r} evaluates JavaScript the visitor does not run. "
            f"Check this control in a browser (bretzel probe)."
        ) from None
    return value if isinstance(value, dict) else {}


def _target_value(el: Element, prop: str) -> str:
    if prop == "checked":
        return "true" if "checked" in el.attrs else "false"
    return json.dumps(el.attrs.get("value", ""))


def store_path(el: Element) -> str | None:
    """The client store value ``el`` is bound to (``bz-model``), if any."""
    m = STORE_PATH.search(el.attrs.get(BZ_MODEL_PREFIX, ""))
    return m[1] if m else None


def resolve_targets(el: Element, spec: str, doc: Element) -> list[Element]:
    """htmx's extended selector (``this``, ``closest``, ``find``, CSS)."""
    out: list[Element] = []
    for part in split_top(spec):
        if part == "this":
            out.append(el)
        elif part.startswith("closest "):
            found = closest(el, lambda a, s=part[8:]: matches(a, s))
            out += [found] if found is not None else []
        elif part.startswith("find "):
            out += select(el, part[5:])[:1]
        elif part == "body":
            out += select(doc, "body")[:1]
        else:
            out += select(doc, part)
    return out


@dataclass
class Request:
    """One request the visitor sends, as the runtime would."""

    method: str
    url: str
    data: list[tuple[str, str]]
    headers: dict[str, str]
    source: Element


@dataclass
class Page:
    """The document a visitor holds, and what the runtime keeps beside it."""

    url: str
    doc: Element
    csrf: str = ""
    page_id: str = ""
    tab: str = ""
    store: dict[str, Any] = field(default_factory=dict)
    config: dict[str, dict[str, Any]] = field(default_factory=dict)
    toasts: list[dict[str, Any]] = field(default_factory=list)
    toast_seq: int = 0
    origin: str = "http://testserver"

    # ── Loading ─────────────────────────────────────────────────────
    @classmethod
    def load(cls, html: str, url: str, tab: str, *, kept: Page | None = None) -> Page:
        """A page from a full document. ``kept``: the page left by a
        navigation that keeps the layout (a boosted link, ``HX-Location``):
        its client store and its toasts stay, the new values only fill
        what is missing (the bridge's *seed*)."""
        doc = parse(html)
        envelope = next(iter(select(doc, ENVELOPE_TAG_NAME)), None)
        config: dict[str, Any] = {}
        if envelope is not None:
            try:
                config = json.loads(envelope.raw_text())
            except ValueError:
                raise VisitorError(f"malformed page envelope on {url}") from None
        page = cls(url=config.get("address") or url, doc=doc, csrf=config.get("csrf") or "",
                   page_id=config.get("page_id") or "", tab=tab)
        if urlsplit(url).netloc:
            page.origin = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        for path, entry in (config.get("client_state") or {}).items():
            for name, value in (entry.get("fields") or {}).items():
                page.store[f"{path}.{name}"] = value
            page.config[path] = entry
        # Seeded at the runtime's boot, whatever the envelope says.
        page.store.setdefault("ColorScheme.default.mode", "system")
        if kept is not None:
            page.store = {**page.store, **kept.store}
            page.config = {**page.config, **kept.config}
            page.toasts, page.toast_seq = kept.toasts, kept.toast_seq
            page.draw_toasts()
        return page

    @property
    def path(self) -> str:
        parts = urlsplit(self.url)
        return parts.path + (f"?{parts.query}" if parts.query else "")

    def absolute(self, url: str) -> str:
        return urljoin(self.origin + self.path, url)

    # ── Out ─────────────────────────────────────────────────────────
    def zones_header(self, zones: list[Element] | None = None) -> str:
        """``X-Bretzel-Zones``: each zone ``id~proof``, no fingerprint."""
        zones = zones if zones is not None else select(self.doc, f"[{DATA_ZONE}]")
        entries = []
        for zone in zones:
            proof = zone.attrs.get(DATA_ZONE_PROOF)
            entries.append(zone.attrs.get(BZ_ID_ATTR, "") + (f"~{proof}" if proof else ""))
        return ",".join(e for e in entries if e)

    def base_headers(self, source: Element) -> dict[str, str]:
        """What every request carries: htmx's headers, then the bridge's."""
        headers = {k: str(v) for k, v in merged_json(source, "hx-headers", source).items()}
        headers[_HX_REQUEST] = "true"
        headers[_HX_CURRENT_URL] = self.origin + self.path
        if source.id:
            headers[_HX_TRIGGER] = source.id
        if source.attrs.get("name"):
            headers[_HX_TRIGGER_NAME] = source.attrs["name"]
        headers[HEADER_PROTOCOL] = PROTOCOL_VERSION
        if self.csrf:
            headers[HEADER_CSRF] = self.csrf
        if self.page_id:
            headers[HEADER_PAGE_ID] = self.page_id
        if self.tab:
            headers[HEADER_TAB] = self.tab
        return headers

    def request_for(self, poster: Element, event_target: Element, *, submitter: Element | None = None) -> Request:
        """The action POST ``poster``'s ``hx-post`` sends."""
        priority: list[tuple[str, str]] = []
        values: list[tuple[str, str]] = []
        form = poster if poster.tag == "form" else enclosing_form(poster)
        if form is not None:
            for el in form_fields(form, self.doc):
                priority += field_pairs(el)
        if poster.tag != "form":
            values += field_pairs(poster)
        if submitter is not None and submitter.attrs.get("name"):
            priority.append((submitter.attrs["name"], submitter.attrs.get("value", "")))
        include, holder = inherited(poster, "hx-include")
        if include and holder is not None:
            for node in resolve_targets(holder, include, self.doc):
                fields = form_fields(node, self.doc) if node.tag == "form" else node.iter()
                for inner in fields:
                    values += field_pairs(inner)
        data = _overridden(values, priority)
        vals = merged_json(poster, "hx-vals", event_target)
        data = _overridden(data, [(k, js_string(v)) for k, v in vals.items() if not isinstance(v, list)]
                           + [(k, js_string(x)) for k, v in vals.items() if isinstance(v, list) for x in v])
        data = _overridden(data, self._snapshot())
        headers = self.base_headers(poster)
        target, _ = inherited(poster, "hx-target")
        if target:
            found = resolve_targets(poster, target, self.doc)
            if found and found[0].id:
                headers[_HX_TARGET] = found[0].id
        zones = self.zones_header()
        if zones:
            headers[HEADER_ZONES] = zones
        carrier = signature_of(event_target)
        if carrier is not None:
            headers[HEADER_BZ_SIG] = carrier.attrs[DATA_BZ_SIG]
            if carrier.attrs.get(DATA_BZ_TS):
                headers[HEADER_BZ_TS] = carrier.attrs[DATA_BZ_TS]
        return Request("POST", poster.attrs["hx-post"], data, headers, poster)

    def _snapshot(self) -> list[tuple[str, str]]:
        """The client store, as ``injectParameters`` sends it."""
        out = []
        for full, value in self.store.items():
            path = full.rsplit(".", 1)[0]
            if self.config.get(path, {}).get("send_to_server") is False:
                continue
            out.append((full, js_string(value)))
        return out

    def refetch_requests(self, qualname: str) -> list[Request]:
        """The refetches a ``state-dirty`` signal for ``qualname`` asks."""
        out = []
        for zone in select(self.doc, f"[{DATA_SUBSCRIBE_STATE}]"):
            if qualname not in zone.attrs[DATA_SUBSCRIBE_STATE].split():
                continue
            url = zone.attrs.get(DATA_SUBSCRIBE_URL)
            if not url:
                continue
            headers = self.base_headers(zone)
            inner = [zone, *[z for z in zone.iter() if z is not zone and DATA_ZONE in z.attrs]]
            headers[HEADER_ZONES] = self.zones_header(inner)
            out.append(Request("GET", url, [], headers, zone))
        return out

    # ── In ──────────────────────────────────────────────────────────
    def apply(self, text: str, source: Element | None, *, swap: bool = True) -> None:
        """Swap a response in: out-of-band parts, then the body into the
        source's target, then the ``<bz-patch>`` tags."""
        fragment = parse(text)
        self._swap_out_of_band(fragment)
        if swap and source is not None:
            target_spec, _ = inherited(source, "hx-target")
            style = (inherited(source, "hx-swap")[0] or "innerHTML").split()[0]
            targets = resolve_targets(source, target_spec, self.doc) if target_spec else [source]
            if targets and style != "none":
                _swap(targets[0], style, list(fragment.children))
        self.apply_patch_tags()

    def _swap_out_of_band(self, fragment: Element) -> None:
        taken: list[Element] = []
        for el in list(fragment.iter()):
            if "hx-swap-oob" in el.attrs and not any(t.contains(el) for t in taken):
                taken.append(el)
        for el in taken:
            value = el.attrs.pop("hx-swap-oob")
            style, _, selector = value.partition(":")
            if style in ("true", "morph", ""):
                style = "outerHTML"
            container = el.parent
            el.remove()
            if container is not None and container.tag == "template" and not container.children:
                container.remove()
            targets = select(self.doc, selector) if selector else (
                [found] if (found := self.doc.find_id(el.id)) is not None else [])
            for target in targets:
                _swap(target, style, [el] if style == "outerHTML" else list(el.children))

    def apply_patch_tags(self) -> None:
        for tag in select(self.doc, PATCH_TAG_NAME):
            tag.remove()
            try:
                payload = json.loads(tag.raw_text())
            except ValueError:
                raise VisitorError(f"malformed patch: {tag.raw_text()[:200]!r}") from None
            self.apply_payload(payload)

    def apply_payload(self, payload: Any) -> None:
        """``applyPayload``: a seed (``config`` present) fills, a push wins."""
        if not isinstance(payload, dict) or not payload.get("patches"):
            return
        seed = bool(payload.get("config"))
        for path, fields in payload["patches"].items():
            if path == "_error":
                self.handle_error(fields)
                return
            if path == "_notifications":
                for one in fields:
                    self.notify(one)
                continue
            for name, value in fields.items():
                key = f"{path}.{name}"
                if not seed or key not in self.store:
                    self.store[key] = value
        for path, entry in (payload.get("config") or {}).items():
            self.config[path] = entry

    def handle_error(self, err: Any) -> None:
        message = (err or {}).get("message") if isinstance(err, dict) else None
        if isinstance(err, dict) and err.get("kind") == "reload":
            raise VisitorError(
                "The server refused the action and asked the page to reload "
                f"(a stale signature or CSRF token): {message or 'no message'}. "
                "A visitor's page is always fresh: this is the app or the test "
                "posting outside what the page rendered."
            )
        self.notify({"variant": "error", "message": message or "Request failed."})

    def apply_error_body(self, status: int, text: str) -> None:
        """``htmx:responseError``: a 4xx/5xx body is not swapped; its
        ``<bz-patch>`` is read out of the raw text, else a generic toast."""
        found = _PATCH_IN_TEXT.findall(text)
        for raw in found:
            self.apply_payload(json.loads(parse(raw).raw_text()))
        if not found:
            self.notify({"variant": "error", "message": f"Request failed ({status})"})

    # ── The toaster ─────────────────────────────────────────────────
    def notify(self, opts: dict[str, Any]) -> None:
        """``$bz.notify``: a toast, normalised as the toaster does."""
        self.toast_seq += 1
        action = opts.get("action")
        self.toasts.append({
            "id": f"visitor-toast-{self.toast_seq}",
            "message": str(opts.get("message") or ""),
            "title": opts.get("title") or "",
            "dismissible": opts.get("dismissible") is not False,
            "action": action if isinstance(action, dict) and (action.get("url") or action.get("run")) else None,
        })
        self.draw_toasts()

    def dismiss(self, toast_id: str) -> None:
        self.toasts = [t for t in self.toasts if t["id"] != toast_id]
        self.draw_toasts()

    def draw_toasts(self) -> None:
        """The toasts, as elements of the page: read by ``should_see``,
        clicked by ``click`` (the action button, the dismiss button)."""
        for old in select(self.doc, f"[{_TOASTER}]"):
            old.remove()
        host = self.doc.find_id("bz-notification-root") or next(iter(select(self.doc, "body")), self.doc)
        dismiss = next((b.attrs["aria-label"] for b in select(self.doc, "button[aria-label]")
                        if b.attrs.get(ON_CLICK, "").startswith("dismiss(")),
                       DEFAULT_TEXTS["notification.dismiss"])
        toaster = Element("div", {_TOASTER: ""})
        for toast in self.toasts:
            box = Element("div", {"role": "status", "id": toast["id"]})
            for line in (toast["title"], toast["message"]):
                if line:
                    piece = Element("div")
                    piece.append(Text(line))
                    box.append(piece)
            action = toast["action"]
            if action:
                attrs = {"type": "button", TOAST_ACTION: toast["id"]}
                if action.get("url"):
                    attrs.update({"hx-post": action["url"], "hx-trigger": "click",
                                  "hx-target": f"#{SINK_ELEMENT_ID}", "hx-swap": "innerHTML",
                                  "hx-vals": json.dumps({"_args": action.get("args", "")}),
                                  DATA_BZ_SIG: action.get("sig", ""), DATA_BZ_TS: action.get("ts", "")})
                else:
                    attrs[ON_CLICK] = action.get("run", "")
                button = Element("button", attrs)
                button.append(Text(str(action.get("label", ""))))
                box.append(button)
            if toast["dismissible"]:
                box.append(Element("button", {"type": "button", "aria-label": dismiss,
                                              TOAST_DISMISS: toast["id"]}))
            toaster.append(box)
        host.append(toaster)


def _overridden(values: list[tuple[str, str]], winners: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """``values`` with every name ``winners`` sets replaced by its values
    (htmx's ``overrideFormData``)."""
    names = {k for k, _ in winners}
    return [(k, v) for k, v in values if k not in names] + winners


def _swap(target: Element, style: str, nodes: list[Element | Text]) -> None:
    """One htmx swap of ``nodes`` at ``target``."""
    for node in nodes:
        if node.parent is not None and isinstance(node, Element):
            node.remove()
    if style == "outerHTML":
        target.replace_with(nodes)
    elif style == "innerHTML":
        target.set_children(nodes)
    elif style == "beforeend":
        for node in nodes:
            target.append(node)
    elif style == "afterbegin":
        for node in nodes:
            node.parent = target
        target.children[0:0] = nodes
    elif style in ("beforebegin", "afterend") and target.parent is not None:
        parent = target.parent
        i = next(i for i, c in enumerate(parent.children) if c is target) + (style == "afterend")
        for node in nodes:
            node.parent = parent
        parent.children[i:i] = nodes
    elif style == "delete":
        target.remove()


def own_value_waits(el: Element) -> bool:
    """``waitsForItsForm``: a control's own value waits for its form's submit."""
    return DATA_BZ_OWN_VALUE in el.attrs and enclosing_form(el) is not None


def is_inert(el: Element) -> bool:
    """``$bz._inert``: under ``aria-disabled="true"``, nothing posts."""
    return closest(el, lambda a: a.attrs.get("aria-disabled") == "true") is not None
