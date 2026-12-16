"""``AnyWidget``: the class, the construction, the render, the server half.

The browser half (``change:``, ``save_changes``, ``msg:custom``,
``signal``, the morph) is ``tests/runtime_js/test_anywidget.py``.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Literal

import pytest
from starlette.testclient import TestClient

from bretzel import AnyWidget, Bretzel, page, ui
from bretzel.components.base.attrs import ComponentDefinitionError, ComponentUsageError
from bretzel.components.base.testing import render_isolated
from bretzel.components.meta.anywidget import read_module
from bretzel.introspect import describe, resolve
from bretzel.introspect.widgets import WidgetDetail
from bretzel.render import serialize_html
from bretzel.runtime.protocol import ROUTE_MODULE
from bretzel.server.handlers import MESSAGES_FIELD, encode_args, posted_messages
from bretzel.server.routing.actions import _deliver_messages, message_parameter
from bretzel.server.routing.modules import module_file
from bretzel.state import ClientState, ServerState, field, submission
from bretzel.state.scopes.client import ClientAction, rendering_scope
from bretzel.state.submission import keep_sent_traits, state_path


class Sheet(AnyWidget):
    _esm = "widget_probe.js"
    _css = "widget_probe.css"
    pages: str
    items: list = []
    tool: Literal["pen", "eraser"] = "pen"
    page: int = 1


class Reader(ServerState, scope="session"):
    page: int = field(default=1)
    note: str = field(default="")


class Pens(ClientState):
    tool: str = field(default="pen")


def _attrs(widget: AnyWidget) -> dict[str, str]:
    html = serialize_html(widget)
    found = dict(re.findall(r'(data-bz-[a-z-]+)="([^"]*)"', html))
    return {k: v.replace("&quot;", '"').replace("&amp;", "&") for k, v in found.items()}


# ── The class ─────────────────────────────────────────────────────────────


def test_the_annotations_are_the_traits() -> None:
    assert list(Sheet.__traits__) == ["pages", "items", "tool", "page"]
    assert Sheet.__traits__["pages"].required
    assert Sheet.BINDABLE_PROPS == ("pages", "items", "tool", "page")


def test_a_module_that_does_not_exist_fails_at_class_creation() -> None:
    with pytest.raises(ComponentDefinitionError, match="does not exist"):
        type("Missing", (AnyWidget,), {"_esm": "nowhere.js", "__module__": __name__})


def test_a_module_outside_the_folder_is_refused() -> None:
    with pytest.raises(ComponentDefinitionError, match="outside"):
        type("Out", (AnyWidget,), {"_esm": "../conftest_nowhere.js", "__module__": __name__})


def test_a_trait_named_like_a_reserved_word_is_refused() -> None:
    with pytest.raises(ComponentDefinitionError, match="cannot be named 'id'"):
        type("Clash", (AnyWidget,), {"_esm": "widget_probe.js", "__module__": __name__,
                                     "__annotations__": {"id": int}})


def test_a_default_of_the_wrong_type_is_refused() -> None:
    with pytest.raises(ComponentDefinitionError, match="is not a int"):
        type("Wrong", (AnyWidget,), {"_esm": "widget_probe.js", "__module__": __name__,
                                     "__annotations__": {"n": int}, "n": "three"})


# ── The construction ──────────────────────────────────────────────────────


def test_an_unknown_trait_is_refused() -> None:
    with render_isolated(), pytest.raises(ComponentUsageError, match="has no trait 'colour'"):
        Sheet(pages="/p.pdf", colour="red")


def test_a_required_trait_must_be_given() -> None:
    with render_isolated(), pytest.raises(ComponentUsageError, match=r"pages=…\) is required"):
        Sheet()


def test_a_value_of_the_wrong_type_is_refused() -> None:
    with render_isolated(), pytest.raises(ComponentUsageError, match="tool"):
        Sheet(pages="/p.pdf", tool="brush")


def test_a_value_that_is_not_json_is_refused() -> None:
    with render_isolated(), pytest.raises(ComponentUsageError, match="not JSON"):
        Sheet(pages="/p.pdf", items=[object()])


def test_a_raw_script_on_message_is_refused() -> None:
    with render_isolated(), pytest.raises(ComponentUsageError, match="JavaScript"):
        Sheet(pages="/p.pdf", on_message="alert(1)")


def test_on_message_takes_a_function_of_one_argument() -> None:
    with render_isolated(), pytest.raises(ComponentUsageError, match="first argument"):
        Sheet(pages="/p.pdf", on_message=home)


# ── The render ────────────────────────────────────────────────────────────


def test_the_element_carries_the_module_and_the_traits() -> None:
    with render_isolated():
        attrs = _attrs(Sheet(pages="/p.pdf", page=3))
    assert attrs["data-bz-esm"].startswith(f"{ROUTE_MODULE}/{__name__}:Sheet/widget_probe.js?v=")
    assert attrs["data-bz-css"].startswith(f"{ROUTE_MODULE}/{__name__}:Sheet/widget_probe.css?v=")
    assert json.loads(attrs["data-bz-traits"]) == {
        "pages": "/p.pdf", "items": [], "tool": "pen", "page": 3}
    assert "data-bz-save" not in attrs and "data-bz-message" not in attrs


def test_a_server_field_is_sent_and_signed_for_saving() -> None:
    with render_isolated():
        reader = Reader()
        reader.page = 4
        with rendering_scope():
            attrs = _attrs(Sheet(pages="/p.pdf", page=reader.page))
    assert json.loads(attrs["data-bz-traits"])["page"] == 4
    save = json.loads(attrs["data-bz-save"])
    assert {"url", "args", "sig", "ts"} <= set(save)
    # Which fields it writes is bound and signed, not posted.
    assert "bz_traits" not in attrs["data-bz-save"]


def test_a_client_field_is_followed_by_its_path() -> None:
    with render_isolated(), rendering_scope():
        attrs = _attrs(Sheet(pages="/p.pdf", tool=Pens().tool))
    assert json.loads(attrs["data-bz-client"]) == {"tool": "Pens.default.tool"}
    assert "data-bz-save" not in attrs


def ops(content: object) -> None:
    """A message handler, at module level as every handler is."""


def test_on_message_registers_a_message_action() -> None:
    with render_isolated():
        attrs = _attrs(Sheet(pages="/p.pdf", on_message=ops))
    assert set(json.loads(attrs["data-bz-message"])) == {"url", "args", "sig", "ts"}


def test_send_is_a_client_action() -> None:
    with render_isolated():
        sheet = Sheet(pages="/p.pdf")
        action = sheet.send({"op": "undo"})
    assert isinstance(action, ClientAction)
    assert "bz-message" in action and '"op": "undo"' in action


def test_a_morph_leaves_the_children_to_the_module() -> None:
    with render_isolated():
        html = serialize_html(Sheet(pages="/p.pdf"))
    assert "data-bz-own-children" in html
    assert re.search(r"<bz-widget[^>]*></bz-widget>", html)


# ── The server half ───────────────────────────────────────────────────────


def _written(monkeypatch) -> list[tuple[type, str, dict]]:
    written: list[tuple[type, str, dict]] = []
    monkeypatch.setattr(submission, "write_submission",
                        lambda instance, values: written.append(
                            (type(instance), instance._key, values)))
    return written


def test_keep_sent_traits_writes_the_bound_fields_only(monkeypatch) -> None:
    written = _written(monkeypatch)
    bound = {"page": [state_path(Reader), "k1", "page"]}
    keep_sent_traits(bz_traits=bound, bz_values=json.dumps({"page": 9, "note": "x"}))
    assert written == [(Reader, "k1", {"page": 9})]


def test_keep_sent_traits_ignores_a_value_that_is_not_an_object(monkeypatch) -> None:
    written = _written(monkeypatch)
    bound = {"page": [state_path(Reader), "k1", "page"]}
    keep_sent_traits(bz_traits=bound, bz_values="[1, 2]")
    keep_sent_traits(bz_traits=bound, bz_values="not json")
    assert written == []


def test_messages_are_read_only_for_a_message_action() -> None:
    plain = encode_args(ops)
    flagged = encode_args(ops, messages=True)
    body = {MESSAGES_FIELD: json.dumps([{"op": 1}, {"op": 2}])}
    assert posted_messages(plain, body) is None
    assert posted_messages(flagged, body) == [{"op": 1}, {"op": 2}]


def test_each_message_calls_the_handler_once_in_order() -> None:
    seen: list[object] = []

    def record(content, form=None):
        seen.append(content)

    assert message_parameter(record, 0) == "content"
    with render_isolated():
        asyncio.run(_deliver_messages(record, None, [], {}, None, [1, {"a": 2}, "three"]))  # type: ignore[arg-type]
    assert seen == [1, {"a": 2}, "three"]


# ── The module, read ──────────────────────────────────────────────────────


def test_the_module_is_read_not_run() -> None:
    facts = read_module(Sheet.__bz_esm__.read_text(encoding="utf-8"))
    assert facts.exports_default and facts.hooks == ("render",)
    assert facts.listens_to == ("page",)
    assert facts.hears_messages and facts.sends_messages
    assert facts.imports == ("./helper.js",) and facts.bare_imports == ()


def test_a_commented_hook_says_nothing() -> None:
    facts = read_module("// render({ model, el }) {}\nexport default {};")
    assert facts.hooks == ()


def test_describe_reads_a_widget_by_its_target() -> None:
    found = resolve(f"{__name__}:Sheet")
    assert isinstance(found, WidgetDetail)
    assert [t.name for t in found.traits] == ["pages", "items", "tool", "page"]
    text = describe(f"{__name__}:Sheet")
    assert "page: int = 1   ← change:page" in text
    assert "msg:custom: heard" in text


# ── The route ─────────────────────────────────────────────────────────────


def test_the_route_serves_the_folder_and_nothing_else() -> None:
    owner = f"{__name__}:Sheet"
    assert module_file(owner, "widget_probe.js") is not None
    assert module_file(owner, "helper.js") is not None
    assert module_file(owner, "../test_interval.py") is None
    assert module_file(owner, "test_anywidget.py") is None
    assert module_file(owner, "../../../../../pyproject.toml") is None
    assert module_file(f"{__name__}:Reader", "widget_probe.js") is None
    assert module_file("not.imported.module:Sheet", "widget_probe.js") is None


@page("/")
def home() -> None:
    Sheet(pages="/p.pdf")
    ui.text("ok")


def test_the_app_serves_the_module_as_javascript() -> None:
    app = Bretzel(secret_key="anywidget-unit-secret-32-bytes!!", title="t", mode="dev")
    app.include(__name__)
    with TestClient(app) as client:
        html = client.get("/").text
        src = re.search(r'data-bz-esm="([^"]+)"', html).group(1).replace("&amp;", "&")
        served = client.get(src)
        assert served.status_code == 200
        assert served.headers["content-type"].startswith("text/javascript")
        assert "export default" in served.text
        assert client.get(f"{ROUTE_MODULE}/{__name__}:Sheet/..%2Ftest_interval.py").status_code == 404
