/* index.js — bootstrap + window.$bz wiring.
 *
 * First in concatenation order but everything heavy runs at
 * DOMContentLoaded, after all modules have registered their pieces on
 * window.$bz. Bootstrap sequence (spec 03-runtime.md §index.js) :
 *
 *   1. Parse <bz-envelope> (one-shot bootstrap blob).
 *   2. Seed the global signal store from envelope.client_state.
 *   3. Register persistence adapters per instance (saved snapshots
 *      overlay envelope defaults).
 *   4. Wire the HTMX bridge listeners.
 *   5. Wire the OS color-scheme listener ($bz._osScheme signal).
 *   6. Scan the document : bz-data scopes + all bz-* directives.
 *      A full page boots on what shows (its scripts close the visible
 *      part, ``render/shell.py``); what it hides follows and is put back
 *      at DOMContentLoaded (``takeLater``, ``render/later.py``).
 *   7. Wire the SSE EventSource + data-bz-subscribe-* zones.
 *   8. Add .bz-ready on <html> (releases [bz-data]{visibility:hidden}),
 *      dispatch bz:ready.
 *
 * Public surface : window.$bz = { version, state, signal, effect,
 * computed, helpers, notify }.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});
  $bz.version = "__PROTOCOL_VERSION__";

  // The transport-config vocabulary the CLIENT consumes, declared in
  // ONE place and copied in the loop below. It is a SYNTACTIC anchor,
  // not style: the gate
  // ``tests/consistency/test_client_state_transport_config.py`` reads
  // this literal to check the server really emits everything we read.
  // Without it, it had to guess the reads with a regex (``cfg.<x>``),
  // which picked up the calendar's ``cfg.mode`` / ``cfg.weekstart`` —
  // and compensated with a hand-written list of names, so did NOT cover
  // the next key. Same role as the ``kind === "…"`` the sibling gate for
  // error kinds anchors on.
  const CONFIG_KEYS = ["send_to_server"];

  // Adopt ONE instance's transport config. Two callers, a single body:
  // the boot (from the ``<bz-envelope>``) and the bridge (from a partial
  // nav's seed ``<bz-patch>``). A ``ClientState`` discovered during a
  // partial nav needs its config as well as its fields: without it,
  // ``send_to_server`` is ignored and ``persist`` has no adapter — so a
  // saved value never reads back.
  //
  // ⚠️ To be called AFTER seeding the instance's fields: ``register``
  // superimposes the already stored snapshot, which must beat the
  // server's defaults ("the user's browser knows better",
  // persistence.js).
  function adoptConfig(path, entry) {
    const cfg = {};
    for (const key of CONFIG_KEYS) cfg[key] = entry[key];
    $bz._config[path] = cfg;
    $bz._persistence.register(path, entry.persist || "memory");
  }
  $bz._adoptConfig = adoptConfig;

  // ── Global typed store : "Class.key.field" → signal ────────────────
  const flat = new Map();
  $bz._store = {
    entries() {
      return flat.entries();
    },
    get(path) {
      // Auto-create on first read so effects subscribe even before the
      // first patch creates the field.
      if (!flat.has(path)) flat.set(path, $bz.signal(undefined));
      return flat.get(path).get();
    },
    peek(path) {
      return flat.has(path) ? flat.get(path).peek() : undefined;
    },
    set(path, value) {
      if (!flat.has(path)) flat.set(path, $bz.signal(value));
      else flat.get(path).set(value);
      if ($bz._persistence) $bz._persistence.notify(path, value);
    },
    // Set an INITIAL value: does nothing if the field already has one.
    //
    // It is what separates "seeding" from "pushing", and the difference
    // cost the user's colour mode: at every partial navigation, the
    // server re-emits ALL the page's instances
    // (`include_unchanged=True`) — with its own values, that is to say
    // the defaults, since it cannot know the browser's. A `set`
    // overwrote them, and since `set` notifies the persistence, the
    // default went into localStorage BEFORE `adoptConfig` went and read
    // the snapshot back from it. The user's choice was destroyed, not
    // merely hidden.
    //
    // `undefined` counts as absent: `get()` auto-creates an empty signal
    // so an effect can subscribe before the first patch, so the signal's
    // existence does not say it carries a value.
    seed(path, value) {
      if (flat.has(path) && flat.get(path).peek() !== undefined) return;
      this.set(path, value);
    },
  };

  // $bz.state.Class.key.field — 3-level proxy over the flat store.
  function level(prefix, depth) {
    return new Proxy(
      {},
      {
        get(_t, key) {
          if (typeof key !== "string") return undefined;
          const path = prefix ? prefix + "." + key : key;
          if (depth === 2) return $bz._store.get(path);
          return level(path, depth + 1);
        },
        set(_t, key, value) {
          if (depth !== 2) {
            throw new Error("bz: only leaf fields of $bz.state are assignable");
          }
          $bz._store.set(prefix + "." + key, value);
          return true;
        },
      },
    );
  }
  $bz.state = level("", 0);

  // ── Notifications ───────────────────────────────────────────────────
  $bz.notify = function (payload) {
    document.dispatchEvent(new CustomEvent("bz:notify", { detail: payload }));
  };

  // A framework text's ``{holes}`` filled — the one filler, for the
  // runtime's texts and a component's (``attachments.js``).
  $bz._fill = function (template, holes) {
    return String(template).replace(/\{(\w+)\}/g, function (hole, name) {
      return holes && name in holes ? String(holes[name]) : hole;
    });
  };
  // A text the RUNTIME writes (``protocol.RUNTIME_TEXTS``), in the page's
  // language: the envelope carries the templates. A key the envelope
  // lacks shows as itself — wrong, but never silent.
  $bz._text = function (key, holes) {
    return $bz._fill(($bz._texts || {})[key] || key, holes);
  };

  // ── Bootstrap ───────────────────────────────────────────────────────
  // SSE opens LAZILY : the EventSource is established the first time a
  // subscribe zone is present — at boot OR after a partial-nav swap that
  // brings one in (hx-boost into the outlet). Without this, landing on a
  // page with no subscribe zone (a list / hub) then boost-navigating to a
  // subscribed page (the stepper) would never open the stream — the
  // runtime only boots once, and the old ``if (!zones.length) return``
  // bailed out for good. ``$bz._ensureSse`` is re-called from the bridge's
  // afterSwap, so a zone arriving via partial nav wires up.
  let _sseUrl = null;
  let _sseStarted = false;

  /* THIS tab's identity, drawn once per page load.
     It designates nothing on the server side, does not survive the tab
     closing, and serves one thing only: letting this tab drop the
     broadcast of what it has just written, and has just received.
     Without it, an action on a shared table costs one more request per
     subscribed zone, each returning exactly what the action has just
     delivered.

     `crypto.randomUUID` is not guaranteed outside a secure context — a
     test `http://192.168.x.x` loses it — hence the fallback. The value
     has no cryptographic requirement: it only has to be unique among
     one person's open tabs. */
  $bz._tabId = (function () {
    try {
      if (window.crypto && window.crypto.randomUUID) {
        return window.crypto.randomUUID();
      }
    } catch (e) { /* insecure context */ }
    return (Date.now().toString(36) + Math.random().toString(36).slice(2, 10));
  })();

  // ── Refetching ONE subscribed zone ────────────────────────────────
  //
  // ⚠️ ``htmx.ajax`` needs a ``source`` here. With none, htmx attaches
  // the request to ``document.body`` — so a page's N zones share ONE
  // element, and its implicit ``hx-sync`` makes them cancel each other.
  // Some zones then never refresh and others stay a round behind. It is
  // not slowness, it is WRONG data displayed indefinitely — and nothing
  // reports it, neither console nor network: the lost requests are never
  // emitted.
  //
  // ``source: zone`` gives each zone back its own request cycle.
  //
  // ── And the coalescing, which is the other half ────────────────────
  //
  // The same SSE event wakes every client on the same millisecond, and
  // two close signals are two requests, the first of which already
  // describes a stale state. Hence a window per zone (we keep the LAST
  // demand) and a random offset per client (we spread the herd).
  //
  // Both numbers are small on purpose: beyond that, a "real time" stops
  // being one. 40 ms of window holds a burst of signals, 60 ms of
  // spread is enough to desynchronise clients the same event wakes
  // together.
  const REFETCH_WINDOW_MS = 40;
  const REFETCH_SPREAD_MS = 60;

  // The offset is drawn ONCE per page: redrawing it at every event
  // would re-synchronise the clients on average, which is exactly what
  // we are trying to avoid.
  const _refetchJitter = Math.random() * REFETCH_SPREAD_MS;

  // Keyed by ELEMENT: a zone replaced by a morph loses its entry with
  // it, and does not inherit the old one's timer.
  const _refetchPending = new WeakMap();

  function refetchZone(zone, url) {
    // A more recent demand replaces the one that was waiting: they
    // describe the same final state, and only the last one knows it.
    clearTimeout(_refetchPending.get(zone));
    _refetchPending.set(zone, setTimeout(function () {
      // The zone's fingerprint rides along, as on an action POST: the
      // server can then patch the zone instead of shipping it whole. The
      // zones inside it too: one redrawn alone moved under its
      // fingerprint (``render/zone_diff.py``, "A zone inside a zone").
      const zones = [zone, ...zone.querySelectorAll("[data-bz-zone]")];
      const headers = { "X-Bretzel-Zones": zones.map($bz._zoneEntry).join(",") };
      // ``target`` is written — the sink, as for an action. Left out, the
      // zone inherits the outlet's and the bridge takes the request for a
      // navigation (traps.md, "Une requête que le runtime émet à la main
      // nomme sa cible").
      window.htmx.ajax("GET", url, {
        source: zone, target: "#__SINK_ID__", swap: "none", headers: headers,
      });
    }, REFETCH_WINDOW_MS + _refetchJitter));
  }
  $bz._refetchZone = refetchZone;

  /* ONE stream per browser, not per tab.
   *
   * HTTP/1.1 gives a browser SIX connections per host. A stream per tab
   * would hold all six from the sixth tab on, and every navigation, action
   * and refetch of every tab would wait for one to free — while the server
   * answers at once, and nothing says why. So the tabs of a browser
   * elect one of them through a Web Lock named after the stream: it opens
   * the ``EventSource`` and relays what arrives on a ``BroadcastChannel``
   * of the same name. When it goes away (closed, reloaded), the browser
   * releases its lock and hands it to the next tab waiting.
   *
   * Without Web Locks (an insecure context: ``http://`` on another host
   * than localhost) each tab opens its own stream, as before.
   *
   * The signal is ``"<state>"``, or ``"<state> <tab>"`` on the writer's
   * session's stream: that tab already has its zones from its action's
   * response, and drops its own echo (``MemoryBroker.publish``).
   *
   * ⚠️ A stream handed over (the leader reloads) misses what is
   * broadcast between the old stream closing and the new one opening —
   * the same blind window as between a page's render and its stream
   * opening, which nothing catches up either. A refetch of every zone of
   * every tab on each handover would cost more than that window does.
   *
   * When EventSource GIVES UP. It retries a dropped stream by itself,
   * but a retry answered with anything other than a 200
   * ``text/event-stream`` — the 502 a proxy returns while the app
   * restarts — closes it for good (``readyState === CLOSED``, per the
   * spec). Left alone, such a restart leaves every open tab deaf to
   * realtime until a reload. So we reopen it ourselves, doubling the
   * delay from 1 s to 30 s; a successful ``open`` resets it.
   *
   * A stream belongs to the SESSION that opened it, and a sign-in or a
   * sign-out gives the browser another one: the leader, opened before,
   * would stay on the old one and the new session's changes would reach
   * no tab. So a tab says its session when it joins (``$bz._csrf``, one
   * token per session), and the leader reopens the stream when it is not
   * the one it holds. No refetch: the tab that joins has just been drawn.
   *
   * ``_sseWasDown``: whatever was broadcast during the gap is lost — the
   * broker does not replay. On the ``open`` that ends a gap, every
   * subscribed zone of every tab refetches once, through the same
   * coalescing window as a ``state-dirty``. */
  const SSE_RETRY_MIN_MS = 1000;
  const SSE_RETRY_MAX_MS = 30000;
  let _sseRetryMs = SSE_RETRY_MIN_MS;
  let _sseWasDown = false;
  let _sseLeading = false;
  let _sseLive = false;
  let _sseChannel = null;
  let _sseSource = null;
  let _sseRetry = 0;
  let _sseSession = null;

  function refetchSubscribedZones(qualname) {
    for (const zone of document.querySelectorAll("[data-bz-subscribe-state]")) {
      // A zone lists the shared states it read (space-separated);
      // refetch when the dirtied state is one of them.
      if (qualname !== undefined) {
        const states = zone.getAttribute("data-bz-subscribe-state").split(" ");
        if (!states.includes(qualname)) continue;
      }
      const url = zone.getAttribute("data-bz-subscribe-url");
      if (url && window.htmx) refetchZone(zone, url);
    }
  }

  // ``"<state>"`` or ``"<state> <writer tab>"``: the writer drops it.
  function onDirty(data) {
    const cut = data.indexOf(" ");
    if (cut >= 0) {
      if (data.slice(cut + 1) === $bz._tabId) return;
      data = data.slice(0, cut);
    }
    refetchSubscribedZones(data);
  }

  /* ``LiveConnection.offline`` (why and when: ``state/live_connection.py``):
   * the browser's word at once, a stream that was OPEN after
   * ``STREAM_LOSS_GRACE_MS`` — past the EventSource's own reconnection
   * (~3 s). A stream that never opened is not "lost". Never posted
   * (``send_to_server: false``, set here: the envelope only carries the
   * config of a state the app rendered). */
  const STREAM_LOSS_GRACE_MS = 5000;
  let _streamLost = false;
  let _streamLossTimer = 0;
  function showOffline() {
    $bz._store.set("LiveConnection.default.offline", navigator.onLine === false || _streamLost);
  }
  function watchTheNetwork() {
    $bz._config["LiveConnection.default"] = $bz._config["LiveConnection.default"]
      || { send_to_server: false };
    showOffline();
    window.addEventListener("offline", showOffline);
    window.addEventListener("online", showOffline);
  }

  // ``connected`` mirrors the stream into ``LiveConnection``; ``gap``
  // asks every zone to refetch what the cut may have hidden. The drop of
  // a stream that was up starts the grace above; any ``open`` ends it.
  function onStatus(status) {
    const wasUp = $bz._store.peek("LiveConnection.default.connected") === true;
    $bz._store.set("LiveConnection.default.connected", status.connected);
    if (status.connected) {
      clearTimeout(_streamLossTimer);
      _streamLost = false;
      showOffline();
    } else if (wasUp) {
      _streamLossTimer = setTimeout(function () {
        _streamLost = true;
        showOffline();
      }, STREAM_LOSS_GRACE_MS);
    }
    if (status.gap) refetchSubscribedZones();
  }

  function share(message) {
    if (_sseChannel) _sseChannel.postMessage(message);
  }

  function openStream() {
    clearTimeout(_sseRetry);
    if (_sseSource) _sseSource.close();
    const source = _sseSource = new EventSource(_sseUrl);
    source.addEventListener("open", function () {
      _sseRetryMs = SSE_RETRY_MIN_MS;
      _sseLive = true;
      const status = { connected: true, gap: _sseWasDown };
      _sseWasDown = false;
      onStatus(status);
      share(status);
    });
    source.addEventListener("error", function () {
      _sseLive = false;
      _sseWasDown = true;
      onStatus({ connected: false });
      share({ connected: false });
      if (source.readyState !== EventSource.CLOSED) return;
      source.close();
      _sseRetry = setTimeout(openStream, _sseRetryMs);
      _sseRetryMs = Math.min(_sseRetryMs * 2, SSE_RETRY_MAX_MS);
    });
    source.addEventListener("state-dirty", function (event) {
      onDirty(event.data);
      share({ dirty: event.data });
    });
  }

  function ensureSse() {
    if (_sseStarted || !_sseUrl) return;
    if (!document.querySelector("[data-bz-subscribe-state]")) return;
    _sseStarted = true;
    // Framework-owned ``LiveConnection`` builtin ClientState : mirror the
    // stream into a store cell apps can bind a live/offline indicator to
    // (``visible=LiveConnection().connected``). Seeded here (not at boot)
    // so only pages that actually follow the stream carry it — its sibling
    // ``offline`` is every page's, seeded at boot. Starts
    // false ; ``open`` flips it true, ``error`` (transient drop) false —
    // EventSource auto-reconnects and fires ``open`` again. A tab that
    // does not hold the stream learns both from the one that does.
    $bz._persistence.register("LiveConnection.default", "memory");
    $bz._store.set("LiveConnection.default.connected", false);
    if (!(window.BroadcastChannel && navigator.locks)) {
      openStream();
      return;
    }
    const name = "bz-sse " + _sseUrl;
    _sseChannel = new BroadcastChannel(name);
    _sseChannel.addEventListener("message", function (event) {
      const message = event.data || {};
      if (typeof message.dirty === "string") onDirty(message.dirty);
      else if (message.ask) {
        const moved = message.session !== _sseSession;
        _sseSession = message.session;
        if (!_sseLeading) return;
        if (moved) openStream();
        else share({ connected: _sseLive });
      } else if (typeof message.connected === "boolean") onStatus(message);
    });
    navigator.locks.request(name, function () {
      _sseLeading = true;
      openStream();
      // Held as long as this page lives: its end releases the lock.
      return new Promise(function () {});
    });
    // A tab joining late asks the leader where the stream stands.
    _sseSession = $bz._csrf;
    share({ ask: true, session: _sseSession });
  }
  $bz._ensureSse = ensureSse;

  // ── A page in two times (``render/later.py``) ────────────────────────
  //
  // What a full page hides at load — a closed dialog's panel, a menu's —
  // arrives after what shows, each piece in a ``<template>`` at the end
  // of ``<body>`` that names its place, an empty ``<template>`` where it
  // stands. Put back, the DOM is the page's in one piece. ``settle`` wires
  // a piece the runtime did not scan yet (the bridge's, as for a swap);
  // without it, the boot's scan that follows covers it.
  //
  // Wired in short slices, not in one block: a page with a few hundred
  // hidden elements would hold the main thread for a hundred milliseconds
  // right after it shows. Nothing shows unwired — a piece is hidden as
  // the server wrote it (a dialog closed by its classes, a menu still in
  // its ``<template bz-teleport>``) — and the first gesture (a pointer, a
  // key, a focus), an exchange about to start, or any other settle wires
  // what is left at once, before the page's own handlers see it.
  const unwired = [];
  let wiring = false;
  const GESTURES = ["pointerdown", "mousedown", "touchstart", "keydown", "focusin"];

  function wireLater() {
    if (wiring) return;
    wiring = true;
    try {
      while (unwired.length) {
        const job = unwired.shift();
        job.nodes.forEach(function (node) {
          if (node.isConnected) job.settle(node);
        });
      }
    } finally {
      wiring = false;
    }
    stopWatching();
  }
  $bz._wireLater = wireLater;

  // A slice of pieces per task, ~12 ms: with one piece per task, the
  // browser recomputes the page's styles between each, and a page of
  // twenty pieces pays that twenty times; a slice keeps the task short and
  // the pauses few.
  const SLICE_MS = 12;
  function wireOne() {
    const start = performance.now();
    wiring = true;
    try {
      while (unwired.length && performance.now() - start < SLICE_MS) {
        const job = unwired.shift();
        job.nodes.forEach(function (node) {
          if (node.isConnected) job.settle(node);
        });
      }
    } finally {
      wiring = false;
    }
    if (unwired.length) setTimeout(wireOne, 0);
    else stopWatching();
  }

  function watch() {
    GESTURES.forEach(function (type) {
      window.addEventListener(type, wireLater, true);
    });
    document.addEventListener("htmx:beforeRequest", wireLater, true);
  }
  function stopWatching() {
    GESTURES.forEach(function (type) {
      window.removeEventListener(type, wireLater, true);
    });
    document.removeEventListener("htmx:beforeRequest", wireLater, true);
    if (!unwired.length && !$bz._laterWired) {
      $bz._laterWired = true;
      document.dispatchEvent(new CustomEvent("bz:later-wired"));
    }
  }

  function takeLater(settle) {
    const places = new Map();
    document.querySelectorAll("template[__LATER_PLACE__]").forEach(function (place) {
      places.set(place.getAttribute("__LATER_PLACE__"), place);
    });
    document.querySelectorAll("template[__LATER_PIECE__]").forEach(function (piece) {
      const place = places.get(piece.getAttribute("__LATER_PIECE__"));
      const nodes = Array.from(piece.content.children);
      if (place) place.replaceWith(piece.content);
      piece.remove();
      if (place && settle) unwired.push({ settle: settle, nodes: nodes });
    });
    if (unwired.length) {
      watch();
      setTimeout(wireOne, 0);
    } else {
      stopWatching();
    }
  }

  // The script that runs here, in ``<body>`` and in turn, closes what
  // shows: the page boots on it now, without waiting for the pieces. In
  // ``<head>``, or ``defer`` / ``async``, it waits for the whole document.
  const here = document.currentScript;
  const early = document.readyState === "loading" && !!here
    && here.parentNode === document.body && !here.defer && !here.async;

  function boot() {
    // The pieces are already there: back in place before the one scan.
    if (!early) takeLater(null);
    let config = null;
    // "__ENVELOPE_TAG__" is substituted at build time from protocol.py.
    const envelope = document.querySelector("__ENVELOPE_TAG__");
    if (envelope) {
      try {
        config = JSON.parse(envelope.textContent);
      } catch (e) {
        console.error("bz: malformed <__ENVELOPE_TAG__>", e);
      }
    }
    $bz._config = {};
    if (config) {
      const clientState = config.client_state || {};
      for (const path of Object.keys(clientState)) {
        const entry = clientState[path];
        // The fields FIRST, the config AFTERWARDS: ``adoptConfig``
        // calls ``register``, which superimposes the stored snapshot —
        // it must overwrite the server's defaults, not the other way
        // round.
        const fields = entry.fields || {};
        for (const field of Object.keys(fields)) {
          $bz._store.set(path + "." + field, fields[field]);
        }
        adoptConfig(path, entry);
      }
      $bz._csrf = config.csrf || null;
      // The page identity, which the bridge sets as a header on every
      // action. Without it, the server forges a new one and the action
      // leaves with a BLANK ``page`` scope state. The page container's
      // ``hx-headers`` alone is not enough: a panel teleported into <body>
      // leaves that container, and a dropdown / dialog / drawer handler
      // would lose the state in silence.
      $bz._pageId = config.page_id || null;
      $bz._endpoints = config.endpoints || {};
      $bz._texts = config.texts || {};

      // ── The address, corrected ─────────────────────────────────────
      //
      // A ``session``-scoped state remembers a sort or a filter beyond
      // navigations: coming back to a bare ``/accounts`` renders a
      // sorted view under an address that says nothing about it, and the
      // copied link shows something else to whoever receives it. The
      // server knows both and sets the right address here.
      //
      // ``replaceState`` and NOT ``pushState``: correcting is not
      // navigating. Stacking an entry at every load would make the back
      // button unusable — it would take two clicks for one move.
      //
      // ``history.state`` is preserved: htmx files its own there, and
      // overwriting it would break its restoration on the entries it
      // created.
      if (config.address) {
        try {
          window.history.replaceState(
            window.history.state, "", config.address,
          );
        } catch (e) {
          // A refused address (a different origin) must not stop the
          // page booting: the address will stay silent, the view is
          // right. We degrade, we do not break.
          console.error("bz: adresse non corrigeable", config.address, e);
        }
      }
    }

    $bz._wireBridge();

    // OS color-scheme derived signal — bz-effects depending on both
    // ColorScheme.mode and the OS preference re-run on either change.
    const osDark = window.matchMedia("(prefers-color-scheme: dark)");
    $bz._osScheme = $bz.signal(osDark.matches ? "dark" : "light");
    osDark.addEventListener("change", function () {
      $bz._osScheme.set(osDark.matches ? "dark" : "light");
    });

    // Framework-owned color scheme. ColorScheme is a builtin ClientState,
    // not app state — so the app never has to instantiate it. Guarantee
    // its ``local`` persistence adapter + store cell exist even when the
    // envelope never carried it (no ``ColorScheme()`` in the app), then
    // drive ``<html>.dark`` LIVE. register() is idempotent : if the
    // envelope already registered the adapter above, this is a no-op ;
    // otherwise it overlays any saved snapshot from localStorage.
    // ⚠️ The mode→dark resolution MUST match the FOUC script in
    // ``render/shell.py`` (which runs pre-paint, before this loads).
    $bz._persistence.register("ColorScheme.default", "local");
    if ($bz._store.peek("ColorScheme.default.mode") === undefined) {
      $bz._store.set("ColorScheme.default.mode", "system");
    }
    // The mode -> dark resolution, in ONE place. The effect below sets
    // it on <html>; ``ColorScheme.toggle()`` (Python) calls it to flip
    // against WHAT IS SEEN and not against the stored token.
    //
    // Without that, starting from ``system`` on a dark OS makes the FIRST
    // click invisible: it writes ``dark``, already the resolved value.
    //
    // Reads two signals, so called INSIDE the effect it keeps tracking.
    $bz._isDark = function () {
      const m = $bz._store.get("ColorScheme.default.mode");
      return (
        m === "dark" ||
        ((m === "system" || m === "auto") && $bz._osScheme.get() === "dark")
      );
    };
    // The switch is INSTANT, like every other framework's: many
    // components carry ``transition-colors`` for their hover, and those
    // transitions would also run on the scheme change, so the page would
    // repaint in a staggered wave. Transitions are suspended for the one
    // frame of the switch — the mechanism next-themes calls
    // ``disableTransitionOnChange``.
    $bz.effect(function () {
      const root = document.documentElement;
      const dark = $bz._isDark();
      if (root.classList.contains("dark") === dark) return;
      const pause = document.createElement("style");
      pause.textContent =
        "*,*::before,*::after{transition:none!important}";
      document.head.appendChild(pause);
      root.classList.toggle("dark", $bz._isDark());
      // Force the new styles to apply while transitions are off, then
      // give transitions back on the next frame.
      window.getComputedStyle(document.body).backgroundColor;
      requestAnimationFrame(function () {
        requestAnimationFrame(function () { pause.remove(); });
      });
    });

    // Before the scan: the shell's offline indicator reads the cell.
    watchTheNetwork();

    // Boot scan timing — exposed as a ``performance.measure`` so the
    // load-handler cost can be attributed (our directive binding vs the
    // debug-only in-browser Tailwind compiler). Negligible overhead, kept
    // permanently for diagnostics : read via
    // ``performance.getEntriesByName("bz:boot-scan")``.
    const _perf = window.performance && performance.mark ? performance : null;
    if (_perf) _perf.mark("bz:scan-start");
    $bz._scan(document.body);
    // htmx processes the page at DOMContentLoaded: until then, a button of
    // what shows would post nothing. Processing twice is a no-op for it.
    if (early && window.htmx) window.htmx.process(document.body);
    if (_perf) {
      _perf.mark("bz:scan-end");
      try {
        _perf.measure("bz:boot-scan", "bz:scan-start", "bz:scan-end");
      } catch (e) {
        /* marks evicted under buffer pressure — ignore */
      }
    }

    if ($bz._endpoints && $bz._endpoints.sse) {
      _sseUrl = $bz._endpoints.sse;
      ensureSse();
    }

    document.documentElement.classList.add("bz-ready");
    document.dispatchEvent(new CustomEvent("bz:ready"));
  }

  if (early) {
    // Registered now, ahead of the modules' own DOMContentLoaded
    // listeners: they find the page whole.
    document.addEventListener("DOMContentLoaded", function () {
      takeLater($bz._settle);
    });
    queueMicrotask(boot);
  } else if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    // Already-ready DOM : defer one microtask so the rest of the
    // bundle (01..06, concatenated after this module) is evaluated
    // before boot() touches $bz._scan / $bz._wireBridge.
    queueMicrotask(boot);
  }
})();
