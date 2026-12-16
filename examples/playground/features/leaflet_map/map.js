// map.js — an AFM module that imports a library by name.
//
// "leaflet" is resolved by the page's import map, from the app's
// vendor/ folder; leaflet.css is linked before render() runs.
import * as L from "leaflet";

const round = (n) => Math.round(n * 10000) / 10000;

export default {
  render({ model, el, signal }) {
    // Leaflet takes over the element it is given: a box of its own, so the
    // attributes the server renders on `el` stay the server's.
    const box = document.createElement("div");
    box.className = "playground-map";
    el.replaceChildren(box);

    const map = L.map(box, { center: model.get("center"), zoom: model.get("zoom") });
    if (model.get("tiles")) {
      L.tileLayer(model.get("tiles"), {
        maxZoom: 19,
        attribution: model.get("attribution"),
      }).addTo(map);
    }
    const marker = L.marker(model.get("marker")).addTo(map);

    // A click moves the marker and writes the trait: Python receives it.
    map.on("click", (event) => {
      const spot = [round(event.latlng.lat), round(event.latlng.lng)];
      marker.setLatLng(spot);
      model.set("marker", spot);
      model.save_changes();
    });
    // A redraw from the server moves it too.
    model.on("change:marker", () => marker.setLatLng(model.get("marker")));

    signal.addEventListener("abort", () => map.remove());
  },
};
