/* anywidget.js — the AnyWidget component's engine: Bretzel hosts AFM modules.
 *
 *   <bz-widget id="…" data-bz-own-children data-bz-esm="/_bz/module/…/sheet.js?v=…"
 *              data-bz-traits='{"page":1}' data-bz-client='{"tool":"Pens.k.tool"}'
 *              data-bz-save='{url,args,sig,ts}' data-bz-message='{url,args,sig,ts}'>
 *
 * ``data-bz-css`` lists the stylesheets to link, space-separated: those of
 * the libraries the module imports (``leaflet.css``), then the widget's own.
 * ``render`` runs once they have loaded: a library reads its own styles as
 * it starts (Leaflet finds its marker images through ``leaflet.css``).
 *
 * The module is an anywidget Front-End Module (https://anywidget.dev/en/afm/):
 * `export default { initialize({model, signal}), render({model, el, signal}) }`,
 * or a factory `export default async () => ({…})`, called once per model.
 *
 * ── A model per widget, a render per element ──────────────────────────
 * The model is keyed by the element's id and module address: a redraw
 * that keeps them keeps the model (``initialize`` ran once), an element
 * that comes back after a zone swap renders again into the same model. The
 * model goes when none of its elements is left in the page — judged a
 * microtask later, so an element MOVED (removed, then inserted) is not
 * torn down on the way.
 *
 * ── The server never touches the children ─────────────────────────────
 * ``data-bz-own-children`` makes the morph (bridge.js) sync the attributes
 * the server rendered and stop there. The traits arrive as an attribute
 * change, which is how ``change:x`` fires — only for the traits whose
 * value differs from the model's.
 *
 * ── What goes up, one request at a time ───────────────────────────────
 * ``save_changes()`` and ``send()`` queue. One request is in flight at a
 * time; what queued meanwhile leaves together — consecutive saves merge
 * (last value wins), consecutive messages travel as one list the server
 * delivers in order, then redraws once.
 *
 * ── Signals ───────────────────────────────────────────────────────────
 * A render's ``signal`` aborts when its element leaves the page or is
 * replaced (another module, another id); the model's, when the model goes.
 * A cleanup function a hook returns runs at that abort, and a listener a
 * hook registered with ``model.on`` is removed at it.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});

  const TAG = "bz-widget";
  const MESSAGE_EVENT = "bz-message";
  const models = new Map();
  const sheets = new Map(); // url → a promise, settled when the sheet loads

  function parse(el, name, fallback) {
    const raw = el.getAttribute(name);
    if (!raw) return fallback;
    try {
      return JSON.parse(raw);
    } catch (err) {
      console.error("[bz-widget] unreadable " + name, err);
      return fallback;
    }
  }

  function copy(value) {
    return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
  }

  function same(a, b) {
    return JSON.stringify(a) === JSON.stringify(b);
  }

  function absolute(url) {
    return new URL(url, document.baseURI).href;
  }

  function linkSheets(urls) {
    const waits = [];
    for (const url of (urls || "").split(/\s+/)) {
      if (!url) continue;
      if (!sheets.has(url)) {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = url;
        link.setAttribute("data-bz-widget-css", "");
        // A sheet that fails still lets the module draw.
        sheets.set(url, new Promise(function (done) {
          link.addEventListener("load", done, { once: true });
          link.addEventListener("error", done, { once: true });
        }));
        document.head.appendChild(link);
      }
      waits.push(sheets.get(url));
    }
    return Promise.all(waits);
  }

  // Run a module's callback without letting its error stop the host.
  function guarded(fn, args) {
    try {
      return fn.apply(null, args || []);
    } catch (err) {
      console.error("[bz-widget]", err);
      return undefined;
    }
  }

  function anySignal(signals) {
    if (AbortSignal.any) return AbortSignal.any(signals);
    const controller = new AbortController();
    for (const s of signals) {
      if (s.aborted) {
        controller.abort();
        break;
      }
      s.addEventListener("abort", function () { controller.abort(); }, { once: true });
    }
    return controller.signal;
  }

  function onAbort(signal, fn) {
    if (typeof fn !== "function") return;
    if (signal.aborted) guarded(fn);
    else signal.addEventListener("abort", function () { guarded(fn); }, { once: true });
  }

  // ── The model ──────────────────────────────────────────────────────

  class Model {
    constructor(key, el) {
      this.key = key;
      this.esm = el.getAttribute("data-bz-esm");
      this.elements = new Set();
      this.listeners = new Map();
      this.values = copy(parse(el, "data-bz-traits", {})) || {};
      // What the server holds, as far as this page knows: what it drew,
      // and what was sent to it since.
      this.served = copy(this.values);
      this.dirty = new Set();
      this.controller = new AbortController();
      this.queue = [];
      this.inflight = false;
      this.effects = [];
      this.client = {};
      this.bindClient(parse(el, "data-bz-client", {}));
      this.ready = this.load();
    }

    // The element whose attributes carry the current actions: the latest
    // one still in the page.
    host() {
      let last = null;
      for (const el of this.elements) if (el.isConnected) last = el;
      return last;
    }

    emit(event, args) {
      const set = this.listeners.get(event);
      if (!set) return;
      for (const cb of Array.from(set)) guarded(cb, args);
    }

    on(event, cb, signal) {
      if (!this.listeners.has(event)) this.listeners.set(event, new Set());
      this.listeners.get(event).add(cb);
      const self = this;
      onAbort(signal, function () { self.off(event, cb); });
    }

    off(event, cb) {
      if (event == null) {
        this.listeners.clear();
        return;
      }
      const set = this.listeners.get(event);
      if (!set) return;
      if (cb == null) set.clear();
      else set.delete(cb);
    }

    // A trait read from a ClientState field follows the field.
    bindClient(paths) {
      for (const e of this.effects) e.dispose();
      this.effects = [];
      this.client = paths || {};
      const self = this;
      for (const name of Object.keys(this.client)) {
        const path = this.client[name];
        let first = true;
        this.effects.push($bz.effect(function () {
          const value = $bz._store.get(path);
          if (first) {
            first = false;
            if (value !== undefined) self.values[name] = copy(value);
            return;
          }
          if (value === undefined || same(value, self.values[name])) return;
          self.values[name] = copy(value);
          self.emit("change:" + name, []);
        }));
      }
    }

    // A trait set here since the last save left: the answer to that save,
    // or an unchanged value, must not undo it. A value the server CHANGED
    // wins over one that was set and never saved.
    newer(name, arrived) {
      if (this.queue.some(function (q) { return q.kind === "save" && name in q.payload; })) {
        return true;
      }
      return this.dirty.has(name) && (this.inflight || same(arrived, this.served[name]));
    }

    // A redraw: the traits the server sent, compared with the model's.
    receive(el) {
      const client = parse(el, "data-bz-client", {});
      if (!same(client, this.client)) this.bindClient(client);
      const traits = parse(el, "data-bz-traits", {});
      for (const name of Object.keys(traits)) {
        if (name in this.client) continue;
        const newer = this.newer(name, traits[name]);
        this.served[name] = copy(traits[name]);
        if (newer || same(traits[name], this.values[name])) continue;
        this.values[name] = copy(traits[name]);
        this.dirty.delete(name);
        this.emit("change:" + name, []);
      }
    }

    get(name) {
      return this.values[name];
    }

    set(name, value) {
      if (same(value, this.values[name])) return;
      this.values[name] = copy(value);
      this.dirty.add(name);
      this.emit("change:" + name, []);
    }

    saveChanges() {
      const saved = {};
      for (const name of this.dirty) {
        const value = this.values[name];
        if (name in this.client) $bz._store.set(this.client[name], copy(value));
        else saved[name] = value;
      }
      this.dirty.clear();
      if (Object.keys(saved).length) this.enqueue("save", saved);
    }

    send(content) {
      this.enqueue("message", copy(content));
    }

    enqueue(kind, payload) {
      this.queue.push({ kind: kind, payload: payload });
      this.pump();
    }

    pump() {
      if (this.inflight || !this.queue.length) return;
      const el = this.host();
      if (!el || !window.htmx) return;
      const kind = this.queue[0].kind;
      const batch = [];
      while (this.queue.length && this.queue[0].kind === kind) batch.push(this.queue.shift().payload);
      const action = parse(el, kind === "save" ? "data-bz-save" : "data-bz-message", null);
      if (!action) {
        if (kind === "message") {
          console.warn("[bz-widget] model.send() with no on_message= on " + el.id + ": dropped.");
        }
        this.pump();
        return;
      }
      const values = { _args: action.args };
      if (kind === "save") {
        const saved = Object.assign.apply(null, [{}].concat(batch));
        values.bz_values = JSON.stringify(saved);
        Object.assign(this.served, copy(saved));
      }
      else values._bz_messages = JSON.stringify(batch);
      el.setAttribute("data-bz-sig", action.sig);
      el.setAttribute("data-bz-ts", action.ts || "");
      this.inflight = true;
      const self = this;
      const done = function () {
        self.inflight = false;
        self.pump();
      };
      const request = window.htmx.ajax("POST", action.url, {
        source: el,
        values: values,
        target: "#__SINK_ID__",
        swap: "innerHTML",
      });
      if (request && request.then) request.then(done, done);
      else done();
    }

    // The facade a hook receives: the AFM model interface, its listeners
    // tied to the hook's signal.
    facade(signal) {
      const self = this;
      return {
        get: function (name) { return self.get(name); },
        set: function (name, value) { self.set(name, value); },
        save_changes: function () { self.saveChanges(); },
        on: function (event, cb) { self.on(event, cb, signal); },
        off: function (event, cb) { self.off(event, cb); },
        send: function (content) { self.send(content); },
      };
    }

    async load() {
      const mod = await import(absolute(this.esm));
      let widget = mod.default;
      if (typeof widget === "function") widget = await widget();
      widget = widget || {};
      if (typeof widget.initialize === "function" && !this.controller.signal.aborted) {
        const signal = this.controller.signal;
        onAbort(signal, await widget.initialize({ model: this.facade(signal), signal: signal }));
      }
      return widget;
    }

    async render(el, styled) {
      const own = new AbortController();
      el._bzAbort = own;
      const signal = anySignal([this.controller.signal, own.signal]);
      let widget;
      try {
        widget = await this.ready;
        await styled;
      } catch (err) {
        console.error("[bz-widget] " + this.esm + " did not load:", err);
        return;
      }
      if (signal.aborted || typeof widget.render !== "function") return;
      try {
        onAbort(signal, await widget.render({ model: this.facade(signal), el: el, signal: signal }));
      } catch (err) {
        console.error("[bz-widget]", err);
      }
    }

    release(el) {
      this.elements.delete(el);
      if (el._bzAbort) el._bzAbort.abort();
      el._bzAbort = null;
      if (this.elements.size) return;
      this.controller.abort();
      for (const e of this.effects) e.dispose();
      this.effects = [];
      this.listeners.clear();
      models.delete(this.key);
    }
  }

  function keyOf(el) {
    return el.id + "|" + el.getAttribute("data-bz-esm");
  }

  function attach(el) {
    // What the server rendered, before the module writes anything: the
    // morph compares the next render with it (bridge.js).
    if (!el._bzServerAttrs) {
      el._bzServerAttrs = {};
      Array.from(el.attributes).forEach(function (a) { el._bzServerAttrs[a.name] = a.value; });
    }
    const key = keyOf(el);
    let model = models.get(key);
    if (!model) {
      model = new Model(key, el);
      models.set(key, model);
    } else {
      model.receive(el);
    }
    el._bzModel = model;
    model.elements.add(el);
    model.render(el, linkSheets(el.getAttribute("data-bz-css")));
  }

  function detach(el) {
    const model = el._bzModel;
    el._bzModel = null;
    if (model) model.release(el);
  }

  class Widget extends HTMLElement {
    static get observedAttributes() {
      return ["data-bz-esm", "data-bz-traits", "data-bz-client"];
    }

    connectedCallback() {
      this._bzLeaving = false;
      if (this._bzModel) return;
      attach(this);
      if (!this._bzHears) {
        this._bzHears = true;
        const el = this;
        this.addEventListener(MESSAGE_EVENT, function (event) {
          if (event.target !== el || !el._bzModel) return;
          event.stopPropagation();
          const detail = event.detail || {};
          el._bzModel.emit("msg:custom", [copy(detail.value), []]);
        });
      }
    }

    disconnectedCallback() {
      this._bzLeaving = true;
      const el = this;
      queueMicrotask(function () {
        if (el._bzLeaving && !el.isConnected) detach(el);
      });
    }

    attributeChangedCallback(name, before, after) {
      const model = this._bzModel;
      if (!model || before === after) return;
      if (name === "data-bz-esm" || keyOf(this) !== model.key) {
        detach(this);
        attach(this);
        return;
      }
      model.receive(this);
    }
  }

  function define() {
    if (!customElements.get(TAG)) customElements.define(TAG, Widget);
  }

  $bz.anywidget = {
    // The models alive, by key — for tests and the console.
    models: models,
  };

  if (document.documentElement.classList.contains("bz-ready")) define();
  else document.addEventListener("bz:ready", define, { once: true });
})();
