// parts.js — a file the module imports relatively: the app serves it
// beside counter.js, under the same address.
export function button(text, onClick, name) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "counter-button";
  b.textContent = text;
  b.dataset.demo = name;
  b.addEventListener("click", onClick);
  return b;
}
