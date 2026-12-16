/* scope.js — bz-data component-scoped state, keyed by bz-id.
 *
 * The piece Datastar lacked and Alpine implemented in the wrong place
 * (the DOM). Scope state lives in a runtime-side Map keyed by the
 * bz-id STRING — not in the DOM, not keyed by element : the node may
 * be replaced by idiomorph, the bz-id attribute is what survives.
 * Confirmed by the Phase 0 spike : a morph that re-emits
 * bz-data="{clicks: 0}" does NOT reset an existing scope.
 *
 * On first encounter of <div bz-data="{open: false, helper() {...}}">:
 *   1. evaluate the object literal ($el / $bz are in scope),
 *   2. wrap non-function fields in signals ; functions become helpers
 *      bound to the scope proxy (so `this.open = ...` writes the scope),
 *   3. stamp bz-id if absent (monotonic counter),
 *   4. store the scope in the Map.
 *
 * On re-encounter (same bz-id — typically after a morph) : reuse
 * existing signals, absorb new fields only, refresh helpers, NEVER
 * reset existing values.
 *
 * Nested scopes : a child bz-data reads its parent's vars, and a write
 * to a var an ancestor owns lands in that ancestor.
 * bz-for item scopes are the SAME component scope plus loop vars, so
 * their writes fall through to the parent.
 *
 * Eviction : _sweepScopes() drops scopes whose bz-id no longer exists
 * in the document — called by the bridge after swaps.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});

  const scopes = new Map(); // bz-id → scope record
  let idCounter = 0;

  function evalDataLiteral(src, el) {
    return new Function("$el", "$bz", "return (" + src + ")")(el, $bz);
  }

  function makeScope(initialParent) {
    // MUTABLE: the parent is RE-RESOLVED (cf. ``reparent``). The traps
    // read it through the variable, never through a captured copy.
    let parent = initialParent;
    const signals = new Map();
    const helpers = new Map();
    // The last value the SERVER rendered for each signal, as JSON — what
    // ``resyncScopes`` compares a fresh render against.
    const seeds = new Map();
    // The ``_serverSync`` keys: the control's value, whose seed is also
    // what a failed request puts back (``undoChoice``).
    const synced = new Set();
    const refs = parent && parent.refs ? Object.create(parent.refs) : {};

    const proxy = new Proxy(
      {},
      {
        has(_t, key) {
          if (typeof key !== "string") return false;
          if (signals.has(key) || helpers.has(key)) return true;
          return parent ? key in parent.proxy : false;
        },
        get(_t, key) {
          if (key === Symbol.unscopables) return undefined;
          if (signals.has(key)) return signals.get(key).get();
          if (helpers.has(key)) return helpers.get(key).bind(proxy);
          if (parent) return parent.proxy[key];
          return undefined;
        },
        set(_t, key, value) {
          if (signals.has(key)) {
            signals.get(key).set(value);
            return true;
          }
          // A var owned by an ancestor scope is written THERE (walk up
          // via the parent proxy), matching Alpine's nested-x-data
          // semantics — e.g. a nested <bz-calendar>{year,month} whose
          // change handler writes the date picker's parent {open,val}.
          if (parent && key in parent.proxy) {
            parent.proxy[key] = value;
            return true;
          }
          signals.set(key, $bz.signal(value));
          return true;
        },
      },
    );

    return {
      signals: signals,
      helpers: helpers,
      seeds: seeds,
      synced: synced,
      // Bumped by each render of the scope: a request answered after one
      // does not overwrite what the server drew (``confirmChoice``).
      rendered: 0,
      refs: refs,
      proxy: proxy,
      parentScope() {
        return parent;
      },
      /* Re-attach this scope to its CURRENT parent.
       *
       * A scope is indexed by its ``bz-id`` STRING and therefore
       * survives its node being replaced — that is intended. But its
       * parent is captured ONCE, at creation: without this call, a node
       * reappearing under another parent would keep the old one for life.
       *
       * An ``hx-boost`` navigation does not reload the runtime: on an id
       * shared between pages, the new page would find the old page's
       * scope, whose parent is a node of the PREVIOUS page, and a write
       * would land in a dead scope, in silence. The pickers' ids are
       * unique per page (``panel_calendar``); this call closes the CLASS,
       * whatever the id collision may be.
       *
       * ``refs`` inherits by PROTOTYPE, so re-attaching means moving the
       * prototype too, otherwise the ``$refs`` would go on resolving at
       * the old parent's. */
      reparent(next) {
        if (next === parent) return;
        parent = next;
        Object.setPrototypeOf(
          refs, next && next.refs ? next.refs : Object.prototype,
        );
      },
      absorb(decl) {
        if (Array.isArray(decl._serverSync)) decl._serverSync.forEach((k) => synced.add(k));
        for (const key of Object.keys(decl)) {
          if (key === "_serverSync") continue; // swap-resync marker, not a signal
          const v = decl[key];
          if (typeof v === "function") helpers.set(key, v);
          else if (!signals.has(key)) {
            signals.set(key, $bz.signal(v));
            seeds.set(key, seedOf(v));
          }
        }
      },
    };
  }

  // Root scope : empty, every name falls through to JS globals.
  const rootScope = makeScope(null);

  /* Item scope for bz-for rows : loop vars shadow, everything else
   * (reads AND writes) falls through to the host component scope. */
  function makeItemScope(parent, initialVars) {
    const vars = {};
    for (const key of Object.keys(initialVars)) {
      vars[key] = $bz.signal(initialVars[key]);
    }
    const proxy = new Proxy(
      {},
      {
        has(_t, key) {
          if (typeof key !== "string") return false;
          return key in vars || key in parent.proxy;
        },
        get(_t, key) {
          if (key === Symbol.unscopables) return undefined;
          if (key in vars) return vars[key].get();
          return parent.proxy[key];
        },
        set(_t, key, value) {
          if (key in vars) {
            vars[key].set(value);
            return true;
          }
          parent.proxy[key] = value; // delegate — same component scope
          return true;
        },
      },
    );
    return { vars: vars, proxy: proxy, refs: parent.refs };
  }

  function ensureScope(el) {
    let id = el.getAttribute("bz-id");
    if (!id) {
      id = "bz-" + ++idCounter;
      el.setAttribute("bz-id", id);
    }
    let scope = scopes.get(id);
    if (!scope) {
      scope = makeScope(parentScopeOf(el));
      scopes.set(id, scope);
    } else {
      // Found again, so potentially under ANOTHER parent than at its
      // creation (cf. ``reparent``). On the same page it is the same
      // object and the call does nothing.
      scope.reparent(parentScopeOf(el));
    }
    scope.absorb(evalDataLiteral(el.getAttribute("bz-data"), el));
    return scope;
  }

  /* Single upward walk shared by scopeFor / parentScopeOf : item scopes
   * (bz-for rows) win first, teleported subtrees resolve at their
   * origin template, bz-data hosts materialise their scope. */
  function findScope(node) {
    while (node) {
      if (node._bzItemScope) return node._bzItemScope;
      if (node._bzScopeHost) {
        node = node._bzScopeHost; // teleported subtree → resolve at origin
        continue;
      }
      if (node.hasAttribute && node.hasAttribute("bz-data")) return ensureScope(node);
      node = node.parentElement;
    }
    return rootScope;
  }

  function parentScopeOf(el) {
    return findScope(el.parentElement);
  }

  /* Nearest scope for any element, self included. */
  function scopeFor(el) {
    return findScope(el);
  }

  function sweepScopes() {
    if (!scopes.size) return;
    const live = new Set();
    for (const el of document.querySelectorAll("[bz-id]")) {
      live.add(el.getAttribute("bz-id"));
    }
    for (const id of Array.from(scopes.keys())) {
      if (!live.has(id)) scopes.delete(id);
    }
  }

  /* Swap-boundary value adoption. ``absorb`` deliberately SKIPS keys
   * whose signal already exists, so a morph that re-emits bz-data never
   * resets live client state (an open dropdown, a half-typed query).
   *
   * The rule, once per swap (after the rescan): **the server wins when
   * the value it renders has CHANGED since its last render.** A key the
   * server keeps rendering the same (``isOpen: false``, ``_query: ''``)
   * leaves the client's value alone; a key it renders differently is
   * adopted — the server changed it on purpose. ``_serverSync`` keys are
   * adopted on every swap, whatever the comparison says — except inside a
   * component whose text field has the focus: there a draft not sent yet
   * gives way only to a server value that MOVED (another tab renamed the
   * field), never to the same value redrawn around it. A field bound to a
   * server state carries its own action, hence a scope with
   * ``_serverSync``: without this, a zone another tab redraws erased what
   * the user was typing.
   *
   * Adopting only ``_serverSync`` keys would not do: only a value stamped
   * as a state field earns the marker, so a value the app COMPUTES
   * (filters read from the URL, a selection from a list) would stay
   * client-owned for good. "Clear filters" would leave the status toggles
   * pressed, "Clear selection" the boxes ticked. Binding-mode
   * inputs need nothing here — their value lives in $bz._store, which
   * the patch envelope updates and which never rides a scope signal.
   *
   * A value adopted here is the SERVER's, not a choice: it is written
   * through ``$bz._writeAsServer`` (``signals.js``), and
   * ``change_emit_effect`` takes it as a new baseline rather than a
   * ``change``. Without it a select that a morph turns into
   * another one posts the server's value back, to the old action — a
   * 403. */
  function resyncScopes(root) {
    if (!root || root.nodeType !== 1 || !scopes.size) return;
    const typingIn = textEntryWithFocus();
    const hosts = [];
    if (root.hasAttribute("bz-data")) hosts.push(root);
    for (const el of root.querySelectorAll("[bz-data]")) hosts.push(el);
    for (const el of hosts) {
      const id = el.getAttribute("bz-id");
      if (!id) continue;
      const scope = scopes.get(id);
      if (!scope) continue;
      let decl;
      try {
        decl = evalDataLiteral(el.getAttribute("bz-data"), el);
      } catch (e) {
        continue;
      }
      if (!decl) continue;
      const forced = Array.isArray(decl._serverSync) ? decl._serverSync : [];
      if (forced.length) scope.rendered++;
      const typing = typingIn && el.contains(typingIn);
      for (const key of Object.keys(decl)) {
        const v = decl[key];
        if (key === "_serverSync" || typeof v === "function") continue;
        const sig = scope.signals.get(key);
        if (!sig) continue;
        const fresh = seedOf(v);
        const moved = scope.seeds.get(key) !== fresh;
        scope.seeds.set(key, fresh);
        if (typing ? moved : moved || forced.includes(key)) {
          $bz._writeAsServer(() => sig.set(v));
        }
      }
    }
  }

  /* A choice — a toggle, a box, a select — shows at the click, before
   * the server has it. When the request fails, the toast says nothing
   * was saved, and the control must agree: it goes back to the last
   * value the server took — its seed, rendered by the server or
   * confirmed by a request it answered.
   *
   * Only the control that SENT the request: its own scope when the
   * request leaves from the control (a checkbox) or from its hidden
   * carrier (a toggle group, a select); a button inside a dialog is
   * neither, and the dialog is not its control — undoing it would close
   * the dialog on the form being saved. Never a text field: what was
   * typed stays on screen, to be sent again. */
  function choiceScopeOf(el) {
    if (!el || el.nodeType !== 1 || isTextEntry(el)) return null;
    let scope = null;
    if (el.hasAttribute("bz-data")) scope = scopeFor(el);
    else if (el.tagName === "INPUT" && el.type === "hidden" && el.hasAttribute("bz-ref")) {
      scope = parentScopeOf(el);
    }
    return scope && scope.synced && scope.synced.size ? scope : null;
  }

  /* What a request from ``el`` carries, taken as it leaves: the seeds
   * of its control if the server answers (``confirmChoice``), the
   * control to put back if it fails (``undoChoice``). */
  function choiceSent(el) {
    const scope = choiceScopeOf(el);
    if (!scope) return null;
    const values = new Map();
    for (const key of scope.synced) {
      const sig = scope.signals.get(key);
      if (sig) values.set(key, seedOf(sig.get()));
    }
    return { scope: scope, values: values, rendered: scope.rendered };
  }

  function confirmChoice(sent) {
    // A render since the request left already wrote what the server took.
    if (!sent || sent.scope.rendered !== sent.rendered) return;
    for (const [key, seed] of sent.values) sent.scope.seeds.set(key, seed);
  }

  function undoChoice(sent) {
    if (!sent) return;
    const scope = sent.scope;
    for (const key of scope.synced) {
      const sig = scope.signals.get(key);
      const seed = scope.seeds.get(key);
      if (!sig || seed === undefined || seedOf(sig.get()) === seed) continue;
      // Written as the server's: the control does not post it back.
      $bz._writeAsServer(() => sig.set(JSON.parse(seed)));
    }
  }

  /* A server value, comparable across renders. */
  function seedOf(v) {
    try {
      return JSON.stringify(v);
    } catch (e) {
      return String(v);
    }
  }

  /* The text field being typed in, if any: its component keeps what the
   * user is typing even when the server's value moved meanwhile. */
  function textEntryWithFocus() {
    const el = document.activeElement;
    return el && el !== document.body && isTextEntry(el) ? el : null;
  }

  /* A field one types a draft in. Not ``helpers.writable``: that one
   * counts a select and a hidden carrier, which are choices here. */
  function isTextEntry(el) {
    if (el.isContentEditable || el.tagName === "TEXTAREA") return true;
    return el.tagName === "INPUT"
      && /^(text|search|email|url|tel|password|number|)$/i.test(el.type || "");
  }

  $bz._scopes = scopes;
  $bz._scopeFor = scopeFor;
  $bz._ensureScope = ensureScope;
  $bz._makeItemScope = makeItemScope;
  $bz._sweepScopes = sweepScopes;
  $bz._resyncScopes = resyncScopes;
  $bz._choiceSent = choiceSent;
  $bz._confirmChoice = confirmChoice;
  $bz._undoChoice = undoChoice;
})();
