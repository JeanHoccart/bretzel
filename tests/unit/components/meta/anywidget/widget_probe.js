// The module the unit tests of AnyWidget declare: read, never run.
import { help } from "./helper.js";

export default {
  render({ model, el }) {
    model.on("change:page", () => help(el));
    model.on("msg:custom", () => {});
    el.onclick = () => model.send({ op: "x" });
  },
};
