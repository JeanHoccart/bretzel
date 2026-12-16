// formula.js — an AFM module that imports a library by name.
//
// "katex" is resolved by the page's import map, from the app's vendor/
// folder; katex.min.css (and the fonts it names) come with it.
import katex from "katex";

export default {
  render({ model, el }) {
    const box = document.createElement("div");
    box.className = "playground-formula";
    box.dataset.demo = "typeset";
    el.replaceChildren(box);

    const typeset = () => {
      // throwOnError: false — a formula being typed shows its error in
      // place instead of throwing.
      katex.render(model.get("tex"), box, {
        displayMode: model.get("display"),
        throwOnError: false,
      });
    };
    typeset();
    model.on("change:tex", typeset);
    model.on("change:display", typeset);
  },
};
