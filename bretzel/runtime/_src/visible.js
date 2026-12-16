/* visible.js — ``on_visible=``: an element fires ``visible`` when it
 * comes on screen.
 *
 * The server marks the element ``data-bz-visible`` (``base/visible.py``);
 * every ``$bz._scan`` hands what it bound to ``$bz._watchVisible``, which
 * puts each marked element under ONE IntersectionObserver. The event is a
 * plain, non-bubbling ``CustomEvent('visible')`` on the element: the
 * client part listens there (``bz-on:visible``), the server part from a
 * hidden carrier (``hx-trigger="visible from:#id"``) — a node inside the
 * element never receives its parent's.
 *
 * It fires on ENTERING the screen, never while staying on it:
 *
 * - an element that arrives already on screen fires once;
 * - one that stays on screen after a redraw does not fire again. The morph
 *   keeps the node of a redrawn element (paired by id), and the node keeps
 *   its state here: the "Load more" sentinel the new rows did not push away
 *   waits for the person, it does not loop;
 * - one that went off screen fires again when it comes back.
 *
 * Under ``inert`` it is off screen: that is how a closed layer is marked
 * (``closed_inert``, ``overlay_wiring.py``), and a closed dialog keeps its
 * place and its size — only ``visibility`` hides it, which the observer
 * does not see. So the observer says where the element is, and ``inert``
 * whether it shows: a ``MutationObserver`` on that one attribute re-reads
 * the elements in the viewport when a layer opens or closes, and the
 * "Load more" of a dialog fires when the dialog opens, again at each
 * reopening. Hidden by ``visibility`` alone, without ``inert``, it counts
 * as on screen.
 *
 * Disabled (``disabled``, under ``aria-disabled``) it does not fire: it
 * still counts as seen, so it fires again only after leaving the screen.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});

  const MARK = "data-bz-visible";
  // element → was it on screen at the last reading. A WeakMap: a node the
  // page dropped is forgotten with it.
  const onScreen = new WeakMap();
  // The watched elements inside the viewport, shown or not: the ones a
  // change of ``inert`` may show or hide.
  const inViewport = new Set();
  let observer = null;

  function forget(el) {
    observer.unobserve(el);
    onScreen.delete(el);
    inViewport.delete(el);
  }

  function read(el) {
    if (!el.isConnected || !el.hasAttribute(MARK)) {
      // Gone, or redrawn without ``on_visible=``: stop watching.
      forget(el);
      return;
    }
    const now = inViewport.has(el) && !el.closest("[inert]");
    const was = onScreen.get(el);
    onScreen.set(el, now);
    if (now && !was && !$bz.helpers.inactive(el)) {
      el.dispatchEvent(new CustomEvent("visible"));
    }
  }

  function report(entries) {
    for (const entry of entries) {
      if (entry.isIntersecting) inViewport.add(entry.target);
      else inViewport.delete(entry.target);
      read(entry.target);
    }
  }

  // A Set may lose the element being visited (``forget``).
  function reread() {
    for (const el of inViewport) read(el);
  }

  $bz._watchVisible = function (els) {
    if (typeof IntersectionObserver === "undefined") return;
    for (const el of els) {
      if (el.nodeType !== 1 || !el.hasAttribute(MARK) || onScreen.has(el)) continue;
      if (!observer) {
        observer = new IntersectionObserver(report);
        new MutationObserver(reread).observe(document.documentElement, {
          attributes: true, attributeFilter: ["inert"], subtree: true,
        });
      }
      onScreen.set(el, false);
      observer.observe(el);
    }
  };
})();
