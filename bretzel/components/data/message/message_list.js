/* message_list.js — ``ui.message_list`` follows its newest message.
 *
 * The behaviour that chat libraries (assistant-ui, Vercel AI Elements,
 * Ant Design X, Gradio, chatscope) share, and test:
 *
 * - **at the bottom, it stays there** — a new message, an answer that
 *   grows word by word, a refresh of the thread: the list scrolls with it;
 * - **scrolled up, it stops following** — the reader is reading; nothing
 *   pulls them down, and « back to the latest message » appears
 *   (``data-away`` on the list, which its theme reads);
 * - **back at the bottom** — by hand or by that button — it follows again;
 * - **it glides** — an answer grows by a few lines at a time: the list
 *   eases to its new bottom instead of jumping there;
 * - **an answer is written, not dropped in** — its text reaches the page in
 *   pieces (a refresh every few tenths of a second); a piece is uncovered
 *   letter by letter until the next one, so that it reads as one stream.
 *   The DOM is the server's, whole and untouched: what is not « written »
 *   yet is a highlight (CSS Custom Highlight API) drawn transparent. A
 *   browser without it, or « reduce motion », shows each piece at once.
 *
 * What grows is watched by a ResizeObserver on the thread (a new node, a
 * longer text, an image that loads: all change its height). The state is
 * kept by the list's id (it always has one): a refresh that morphs it
 * strips ``data-away`` — the server never renders it —, one that replaces
 * the element loses its scroll; both are put back after each settle,
 * where the reader was. A list met for the first time starts at its
 * bottom.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});
  const LIST = "[data-bz-message-list]";
  const NEAR = 48; // px from the bottom that still count as « at the bottom »
  // By the list's id, not its element: a refresh may replace the element,
  // and what the reader did (scrolled up, to where) must survive it.
  const states = new Map(); // id → {stuck, top}
  const watched = new WeakSet(); // elements already observed

  function smooth() {
    return !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function toBottom(list) {
    list.scrollTop = list.scrollHeight;
  }

  // Ease to the bottom, wherever it is by then. A far one is reached at once.
  function follow(list) {
    const state = stateOf(list);
    if (state.frame) return;
    if (!smooth()) { toBottom(list); return; }
    state.frame = requestAnimationFrame(function step() {
      state.frame = 0;
      if (!state.stuck || state.held || !list.isConnected) return;
      const gap = list.scrollHeight - list.clientHeight - list.scrollTop;
      if (gap < 1) return;
      if (gap > list.clientHeight) toBottom(list);
      else list.scrollTop += Math.max(1, gap * 0.2);
      state.frame = requestAnimationFrame(step);
    });
  }

  function stateOf(list) {
    let state = states.get(list.id);
    if (!state) {
      state = { stuck: true, top: 0, held: false, frame: 0 };
      states.set(list.id, state);
    }
    return state;
  }

  function mark(list) {
    list.toggleAttribute("data-away", !stateOf(list).stuck);
  }

  function adopt(list) {
    const known = states.has(list.id);
    const state = stateOf(list);
    if (!watched.has(list)) {
      watched.add(list);
      const thread = list.firstElementChild;
      if (thread && window.ResizeObserver) {
        new ResizeObserver(function () {
          if (stateOf(list).stuck) follow(list);
        }).observe(thread);
      }
      list.addEventListener("scroll", function () {
        const s = stateOf(list);
        const near = list.scrollHeight - list.scrollTop - list.clientHeight < NEAR;
        // Only a move UP leaves the bottom: while the list glides down to it,
        // it is further than « near », and still following.
        s.stuck = near || (s.stuck && list.scrollTop >= s.top - 1);
        s.top = list.scrollTop;
        mark(list);
      }, { passive: true });
      // The reader's hand wins over the glide.
      list.addEventListener("wheel", function (e) {
        if (e.deltaY >= 0 || list.scrollTop <= 0) return;
        stateOf(list).stuck = false;
        mark(list);
      }, { passive: true });
      list.addEventListener("touchstart", function () { stateOf(list).held = true; },
        { passive: true });
      for (const end of ["touchend", "touchcancel"]) {
        list.addEventListener(end, function () {
          const s = stateOf(list);
          s.held = false;
          if (s.stuck) follow(list);
        }, { passive: true });
      }
      // A new element of a list met before: back where the reader was.
      if (known && !state.stuck) list.scrollTop = state.top;
      if (state.stuck) toBottom(list);
    } else if (state.stuck) {
      follow(list);
    }
    mark(list);
    write(list);
  }

  // ── The answer being written ─────────────────────────────────────

  const LETTERS = 40; // a second, at least
  const PIECE = 0.5; // seconds to uncover what just arrived
  const unwritten = window.CSS && CSS.highlights && window.Highlight ? new Highlight() : null;
  if (unwritten) CSS.highlights.set("bz-unwritten", unwritten);
  const pens = new Map(); // message id → {shown, total, speed}
  let writing = 0, last = 0;

  // Takes up the messages that say they are being written.
  function write(list) {
    if (!unwritten || !smooth()) return;
    list.querySelectorAll("[data-bz-writing][id]").forEach(function (message) {
      if (!pens.has(message.id)) pens.set(message.id, { shown: 0, total: 0, speed: LETTERS });
    });
    if (pens.size && !writing) { last = performance.now(); stroke(last); }
  }

  function stroke(now) {
    // A frame's own time may be a hair before the ``performance.now()`` it follows.
    const elapsed = Math.max(0, Math.min(0.1, (now - last) / 1000));
    last = now;
    unwritten.clear();
    pens.forEach(function (pen, id) {
      const message = document.getElementById(id);
      const body = message && message.querySelector("[data-bz-message-text]");
      const going = message && message.hasAttribute("data-bz-writing");
      const texts = [];
      let total = 0;
      if (body) {
        const walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
        while (walk.nextNode()) { texts.push(walk.currentNode); total += walk.currentNode.length; }
      }
      if (total !== pen.total) {
        pen.total = total;
        pen.speed = Math.max(LETTERS, (total - pen.shown) / PIECE);
      }
      pen.shown = Math.min(total, pen.shown + pen.speed * elapsed);
      if (pen.shown >= total) {
        if (!going) pens.delete(id);
        return;
      }
      let at = Math.floor(pen.shown);
      const first = texts.find(function (t) {
        if (at < t.length) return true;
        at -= t.length;
        return false;
      });
      const rest = new Range();
      rest.setStart(first, at);
      rest.setEndAfter(body.lastChild);
      unwritten.add(rest);
    });
    writing = pens.size ? requestAnimationFrame(stroke) : 0;
  }

  // ``message_input.js``: the message just sent, in the thread on screen
  // before the server has it. False when no thread shows.
  $bz._echoMessage = function (node) {
    const list = Array.from(document.querySelectorAll(LIST)).find(function (one) {
      return one.getClientRects().length > 0;
    });
    if (!list || !list.firstElementChild) return false;
    list.firstElementChild.appendChild(node);
    stateOf(list).stuck = true; // one who writes looks at what follows
    mark(list);
    follow(list);
    return true;
  };

  function scan(root) {
    (root && root.querySelectorAll ? root : document).querySelectorAll(LIST).forEach(adopt);
    if (root && root.matches && root.matches(LIST)) adopt(root);
  }

  document.addEventListener("DOMContentLoaded", function () { scan(document); });
  document.addEventListener("htmx:load", function (e) { scan(e.target); });
  document.addEventListener("htmx:afterSettle", function () {
    document.querySelectorAll(LIST).forEach(adopt);
  });

  document.addEventListener("click", function (e) {
    const button = e.target.closest && e.target.closest("[data-bz-message-list-bottom]");
    const list = button && button.closest(LIST);
    if (!list) return;
    stateOf(list).stuck = true;
    follow(list);
    mark(list);
  });
})();
