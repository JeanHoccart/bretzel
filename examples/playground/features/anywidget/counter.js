// counter.js — an anywidget front-end module (AFM), hosted by Bretzel.
//
// The module draws everything inside `el`; the server never touches it.
// It reads the traits with model.get, hears them change with
// model.on("change:<trait>"), writes one back with model.set +
// model.save_changes(), and talks to the server with model.send.
import { button } from "./parts.js";

export default {
  render({ model, el, signal }) {
    const label = document.createElement("div");
    label.className = "counter-label";
    const value = document.createElement("div");
    value.className = "counter-value";
    value.dataset.demo = "value";
    const step = document.createElement("div");
    step.className = "counter-step";
    step.dataset.demo = "module-step";

    const move = (sign) => {
      model.set("count", model.get("count") + sign * model.get("step"));
      model.save_changes();
    };
    const minus = button("−", () => move(-1), "minus");
    const plus = button("+", () => move(1), "plus");
    const ping = button("Tell the server", () => {
      model.send({ op: "ping", count: model.get("count") });
    }, "ping");
    ping.classList.add("counter-ping");

    const row = document.createElement("div");
    row.className = "counter-row";
    row.append(minus, value, plus);
    el.replaceChildren(label, row, step, ping);

    const draw = () => {
      label.textContent = model.get("label");
      value.textContent = String(model.get("count"));
      step.textContent = `step ${model.get("step")}`;
    };
    draw();
    // A trait that changes — a redraw from the server, the slider in the
    // browser — redraws the parts that show it.
    model.on("change:count", draw);
    model.on("change:step", draw);
    model.on("change:label", draw);

    // What a Python button sends (`counter.send({"op": "reset"})`).
    model.on("msg:custom", (msg) => {
      if (msg && msg.op === "reset") {
        model.set("count", 0);
        model.save_changes();
        model.send({ op: "reset", count: 0 });
      }
    });

    // The element left the page: nothing to undo here (the listeners
    // registered above go with the signal), kept to show where it goes.
    signal.addEventListener("abort", () => {
      el.dataset.aborted = "yes";
    });
  },
};
