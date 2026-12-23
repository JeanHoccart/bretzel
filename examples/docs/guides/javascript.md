# Your own JavaScript

A Bretzel app writes no JavaScript in its pages. When it needs some, for a
map, an editor, a formula or a drawing surface, the JavaScript goes in one
place: a module next to a Python class, which the page hosts and keeps in
step with your state.

## When, and when not

Write a widget when a JavaScript library or the page itself does the work:
Leaflet draws a map, KaTeX typesets a formula, a canvas takes ink. Most needs
that feel like JavaScript have a Python form:

| You want | Use instead |
|---|---|
| Show, hide, open or filter as the person types | a `ClientState` field and its actions: no request, no JavaScript ([Client expressions](/expressions)) |
| A chart | `ui.line_chart`, `ui.bar_chart`…, drawn by the server ([Charts](/charts)) |
| Copy to the clipboard, print, share | `bretzel.copy(…)` and the others ([Browser features](/browser)) |
| Run something on the server | a Python function in `on_click=` ([Actions](/actions)) |

A string of JavaScript in an `on_click=` is refused when the page is drawn,
and `bretzel check` points at it.

## The Python class

Subclass `AnyWidget`. `_esm` names the module, next to the Python file, and
`_css` its stylesheet, if it has one. Each annotation is a field of the
widget, typed like a state field. The class sits at the top of a module: the
page finds its JavaScript through the class's import path.

```python
from bretzel import AnyWidget, refreshable, ui
from bretzel.state import PageState, field


class Map(AnyWidget):
    _esm = "map.js"           # next to this Python file
    _css = "map.css"          # optional
    center: list = [48.8566, 2.3522]
    zoom: int = 12
    marker: list = [48.8584, 2.2945]
    tiles: str = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"


class Spot(PageState):
    marker: list = field(default_factory=lambda: [48.8584, 2.2945])


@refreshable
def map_zone() -> None:
    spot = Spot()
    Map(marker=spot.marker)    # a click on the map writes Spot.marker
    lat, lng = spot.marker
    ui.text(f"The server sees the marker at {lat:.4f}, {lng:.4f}.")
```

A field without a default must be given. An unknown field, a value of the
wrong type or a value that isn't JSON is refused when the widget is built,
not in the browser. A field can't take a name the call already uses: `id`,
`classes`, `attrs`, `send`, `on_message` or any `on_*`.

## The module

The module follows the format of the [anywidget](https://anywidget.dev/en/afm/)
project, which Jupyter and marimo also host: a JavaScript module whose default
export has `initialize` (once) and `render` (once per element). It reads a
field with `model.get`, hears it change with `model.on`, and writes one back
with `model.set` and `model.save_changes`.

```js
// map.js
import * as L from "leaflet";   // from the app's vendor/ folder

export default {
  render({ model, el, signal }) {
    const box = document.createElement("div");
    el.replaceChildren(box);

    const map = L.map(box, { center: model.get("center"), zoom: model.get("zoom") });
    L.tileLayer(model.get("tiles"), { maxZoom: 19 }).addTo(map);
    const marker = L.marker(model.get("marker")).addTo(map);

    map.on("click", (event) => {
      const spot = [event.latlng.lat, event.latlng.lng];
      marker.setLatLng(spot);
      model.set("marker", spot);
      model.save_changes();          // writes Spot.marker on the server
    });
    model.on("change:marker", () => marker.setLatLng(model.get("marker")));

    signal.addEventListener("abort", () => map.remove());
  },
};
```

What the module draws inside its element is its own: when the server draws
the page again, the element keeps it. `signal` aborts when the element leaves
the page or is replaced, which is where to clean up. The app serves the
module, its stylesheet and the files they import (`./parts.js`), behind its
sign-in, and they work under a strict Content Security Policy.

## Fields and state

What you give a field decides where `save_changes()` writes:

| You give | The module | `save_changes()` |
|---|---|---|
| a plain value | `model.get("x")`, and `change:x` when the server draws a new value | writes nowhere |
| a server state field (`spot.marker`) | the same | writes it into the state; the parts of the page that read it are drawn again |
| a `ClientState` field (`stride.step`) | `change:x` as soon as anything in the page changes it | writes it in the browser, with no request |

What a save may write is fixed when the page is drawn, and signed; the
request only brings values. Give a field the state field itself, not an
expression built from it: compute in the module. A field that holds a dict or
`None` can't be traced back to its state, so it is sent as a plain value.

## Messages

Two directions. `model.send(content)` in the module calls the `on_message=`
function on the server, once per message, in order. `widget.send(content)` in
Python is a client action: in an `on_click=`, it fires `msg:custom` in the
module, with no request.

```python
from bretzel import AnyWidget, ui
from bretzel.state import ClientState, PageState, field


class Counter(AnyWidget):
    _esm = "counter.js"
    count: int = 0
    step: int = 1


class Tally(PageState):
    count: int = field(default=0)


class Stride(ClientState):
    step: int = field(default=1)


def heard(content: dict) -> None:
    """Called with each model.send(...) of the module, in order."""


tally, stride = Tally(), Stride()
counter = Counter(count=tally.count, step=stride.step, on_message=heard)
ui.slider(value=stride.step, min=1, max=10)   # the module hears change:step
ui.button("Reset", on_click=counter.send({"op": "reset"}))
```

```js
// counter.js, inside render({ model, el, signal })
model.send({ op: "ping", count: model.get("count") });   // calls heard(content)

model.on("msg:custom", (msg) => {                        // counter.send(...)
  if (msg.op === "reset") {
    model.set("count", 0);
    model.save_changes();
  }
});
```

Messages sent while a request is on its way leave together and make one
redraw. A function on the server can't send to the module: it changes a
state field given to the widget, and the module hears `change:<field>`.

## A library, without npm

A module imports a library by its name. The library is downloaded once into
the app's `vendor/` folder, checked against its fingerprint, and committed
with the app, which serves it. No npm, no build, and nothing loaded from
another site when the page opens.

```bash
bretzel vendor add leaflet       # in the app's folder, next to main.py
bretzel vendor list              # what the app has
bretzel vendor verify            # are the files still those of the manifest?
bretzel vendor remove leaflet
```

`add` is the only command that goes on the network. It writes
`vendor/<name>@<version>/` and the manifest `vendor/bretzel-vendor.toml`,
which pins the version and the fingerprint of every file kept. The page then
resolves `import * as L from "leaflet"` to the app's copy, links the library's
stylesheet before the widget's, and runs `render` once it is loaded.

Leaflet and KaTeX are known by name. Any other package needs the SHA-256 of
its archive, and must come as a single file: a library that imports another
one is refused, because Bretzel doesn't resolve dependencies.

```bash
bretzel vendor add https://registry.npmjs.org/x/-/x-1.2.3.tgz --sha256 <fingerprint>
```

The app serves the library, not what the library fetches. Map tiles come from
a tile server, which the app allows in its policy:

```python
app = Bretzel(
    csp=True,
    csp_sources={"img-src": ["https://tile.openstreetmap.org"]},
)
```

## What the tools say about a widget

`bretzel describe` reads a widget of your app as it reads a component: its
module, its fields with their type and default, and what the module really
listens to. Give it the widget's import path:

```bash
bretzel describe myapp.map:Map
```

`bretzel check` reads the module next to the Python file, without running it,
and stops at the line of:

- an `_esm` or `_css` that names no file;
- a module with no default export, or with neither `render` nor `initialize`;
- an import of a library the app's `vendor/` doesn't have, with the
  command to run (`bretzel vendor add <library>`);
- a `vendor/` whose files no longer match its manifest;
- an `on_message=` on a widget whose module never calls `model.send`;
- a keyword that is no field of the class.

## Complete examples

Three pages of the playground, each a Python file and its module:
[a counter](https://github.com/JeanHoccart/bretzel/tree/main/examples/playground/features/anywidget)
with the three kinds of field and messages both ways,
[a Leaflet map](https://github.com/JeanHoccart/bretzel/tree/main/examples/playground/features/leaflet_map),
and [a KaTeX formula](https://github.com/JeanHoccart/bretzel/tree/main/examples/playground/features/katex_formula)
that follows a text area.
