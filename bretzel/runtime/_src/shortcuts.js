/* shortcuts.js — ``keyshortcuts=``: the key acts on the element carrying
 * ``aria-keyshortcuts``.
 *
 * The server puts the standard attribute on the element that acts
 * (``base/shortcuts.py``): shortcuts separated by spaces, each one
 * modifiers then a key joined by ``+`` — ``Control+K Meta+K``,
 * ``Escape``. One listener for the document; on a match:
 *
 * - a field (a text input, a textarea, a select, an editable surface, a
 *   slider…) takes the focus and selects its content;
 * - anything else is clicked.
 *
 * It does not act:
 *
 * - on an element hidden, disabled, or under ``aria-disabled`` / ``inert``;
 * - outside the modal on top while one is open;
 * - for a key without Control, Meta or Alt while the person types in
 *   another field (Shift alone writes a character);
 * - when something before it took the key (``defaultPrevented``) — an
 *   open dialog, menu or list, a drag in progress: whatever consumes
 *   Escape calls ``preventDefault()`` (``$bz.helpers.escapeKey``'s round
 *   for the overlays), and this listener, on ``window``, comes after them
 *   all;
 * - on a repeat, or during an IME composition.
 *
 * Several elements answering the same shortcut: the first in the page
 * acts, with a console warning.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});

  const ATTR = "aria-keyshortcuts";
  // The format's names for the two characters it reserves.
  const RESERVED = {Space: " ", Plus: "+"};
  const FIELD_ROLES = /^(textbox|searchbox|slider|spinbutton)$/;

  // "Control+K Meta+K" → [{mods: {Control: true}, key: "K"}, …], by value.
  const parsed = new Map();
  function parse(value) {
    let list = parsed.get(value);
    if (list) return list;
    list = [];
    for (const one of value.trim().split(/\s+/)) {
      const parts = one.split("+");
      const key = parts.pop();
      if (!key) continue;
      const mods = {};
      for (const m of parts) mods[m] = true;
      list.push({mods: mods, key: RESERVED[key] || key});
    }
    parsed.set(value, list);
    return list;
  }

  function sameKey(e, key) {
    if (key.length !== 1) return e.key === key;
    if (e.key.toLowerCase() === key.toLowerCase()) return true;
    // Alt changes the character on a Mac (Alt+K types "˚"): the physical
    // key then says which letter or digit it was.
    return e.altKey && (e.code === "Key" + key.toUpperCase() || e.code === "Digit" + key);
  }

  function pressed(e, shortcut) {
    const m = shortcut.mods;
    if (!!m.Control !== e.ctrlKey || !!m.Meta !== e.metaKey || !!m.Alt !== e.altKey) return false;
    // Shift is part of a symbol ("?" needs it on most layouts): judged on a
    // letter or a named key only.
    const symbol = shortcut.key.length === 1 && shortcut.key.toLowerCase() === shortcut.key.toUpperCase();
    if (!symbol && !!m.Shift !== e.shiftKey) return false;
    return sameKey(e, shortcut.key);
  }

  // A field takes the focus: one the keyboard writes in, a slider, or an
  // element with a field's role.
  function isField(el) {
    if ($bz.helpers.writable(el) || (el.tagName === "INPUT" && el.type === "range")) return true;
    return FIELD_ROLES.test(el.getAttribute("role") || "");
  }

  function usable(el) {
    return !$bz.helpers.inactive(el) && $bz.helpers.shown(el);
  }

  function act(el) {
    if (isField(el)) {
      el.focus();
      if (typeof el.select === "function") el.select();
    } else {
      el.click();
    }
  }

  window.addEventListener("keydown", function (e) {
    // No ``key``: the keydown a browser's autofill sends.
    if (!e.key || e.defaultPrevented || e.repeat || e.isComposing) return;
    // A key without Control, Meta or Alt while the person types: only the
    // field they type in may answer it — no walk of the page per letter.
    const bare = !(e.ctrlKey || e.metaKey || e.altKey);
    const active = document.activeElement;
    const pool = bare && $bz.helpers.typing()
      ? (active.hasAttribute(ATTR) ? [active] : [])
      : document.querySelectorAll("[" + ATTR + "]");
    const top = $bz.helpers.topModal();
    const hits = [];
    for (const el of pool) {
      if (!parse(el.getAttribute(ATTR)).some(function (s) { return pressed(e, s); })) continue;
      if (top && !$bz.helpers.within(top, el)) continue;
      if (!usable(el)) continue;
      hits.push(el);
    }
    if (!hits.length) return;
    const target = hits[0];
    if (hits.length > 1) {
      console.warn("bz: " + hits.length + " elements answer " + JSON.stringify(e.key) +
        "; the first in the page acts.", hits);
    }
    e.preventDefault();
    act(target);
  });
})();
