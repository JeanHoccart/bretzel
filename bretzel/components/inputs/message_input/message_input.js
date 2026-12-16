/* message_input.js — what ``ui.message_input`` does in the browser.
 *
 * Document-level listeners, not a scope per box: a box swapped in by a
 * morph needs nothing re-wired. Every listener looks for the box it
 * concerns (``[data-bz-message-input]``, a ``<form>``) and does nothing
 * elsewhere. The behaviours follow those of chat libraries and their
 * tests (assistant-ui, Vercel AI Elements, Ant Design X, Streamlit,
 * Gradio, chatscope, Stream):
 *
 * - **Enter sends, Shift+Enter breaks the line** — never during an IME
 *   composition, nor on the Enter that ends one (Safari fires it after
 *   ``compositionend``, as keyCode 229). On a touch screen Enter breaks the
 *   line (the round button sends), as assistant-ui does. Sending is the
 *   form's own ``requestSubmit``: no request is built here.
 * - **Nothing to send reads as off.** With neither text nor file, the box
 *   carries ``data-empty`` (the theme dims the round button) and the button
 *   ``aria-disabled``: a box holding only an app's chip would otherwise
 *   promise a send it refuses. Kept in step as one types, joins or removes
 *   a file, and after a send empties the box.
 * - **Never empty, never twice.** A submit with neither text nor file, one
 *   while an answer is written (the round button hidden or absent), or one
 *   while the box's request is still in flight, is stopped before htmx
 *   sees it (capture phase). A box with no server action never leaves
 *   natively either — the browser would reload the page.
 * - **Emptied at once, given back on failure.** As the request leaves
 *   (``htmx:beforeSend``: the values are already taken), the text and the
 *   files go — what is typed while the server answers is kept — and come
 *   back if the request fails, unless something new was typed meanwhile.
 * - **Shown at once** (``echo``): the message is added to the thread as the
 *   request leaves, in the very shape the server will give it (a
 *   ``<template>`` it rendered); the thread's own refresh takes its place.
 * - **Focus** returns to the text after a send by the round button. On a
 *   touch screen only if one was typing: after a dictation, the keyboard
 *   would open over the answer.
 * - **Escape stops** the answer being written (the « Arrêter » button),
 *   which reads as pressed at once (``data-stopping``).
 * - **Backspace on an empty text** removes the last file joined.
 * - **The counter** of ``max_length`` follows what is typed.
 * - **The microphone** — the browser's dictation (Web Speech API), in the
 *   page's language, appended to what is written. The box says where it
 *   stands (``data-voice``: ``starting`` — the browser may be asking for
 *   the permission —, ``listening``, ``error``), in words beside the
 *   button, with the time spent; put back after a morph, which strips it.
 *   A message that leaves takes what is shown, and nothing heard is
 *   written after it: ``stop()`` still delivers a last result, which
 *   filled the emptied box again. Typing ends it too. The page says the
 *   browser can dictate (``html[data-bz-can-dictate]``), so a morph
 *   re-rendering it changes nothing.
 * - **Files dropped on the box** join, as the clip's picker would: the
 *   box's ``ui.attachments`` listens on it (``drop="form"``). A box switched
 *   off, or taking no file, lets nothing through — and here, never lets the
 *   browser open the dropped file instead of the page.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});
  const BOX = "[data-bz-message-input]";
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const touch = window.matchMedia("(pointer: coarse)");
  const drafts = new WeakMap(); // form → {text, files} while its request is out
  let voice = null; // the dictation going on: {rec, form, phase, since, timer}

  if (Recognition) document.documentElement.setAttribute("data-bz-can-dictate", "");

  function field(form) { return form.querySelector("[data-bz-message-field]"); }
  // The box's ``ui.attachments`` scope — its ``clear()``, ``handleFiles()``,
  // ``removeFile()``, ``files``.
  function uploader(form) {
    const el = form.querySelector("[data-bz-attachments]");
    return el && $bz._scopeFor ? $bz._scopeFor(el).proxy : null;
  }

  function busy(form) {
    const send = form.querySelector("[data-bz-message-send]");
    return !send || send.disabled || send.offsetParent === null;
  }

  function empty(form) {
    const text = field(form);
    const files = form.querySelector("input[type=file]");
    return !(text && text.value.trim()) && !(files && files.files && files.files.length);
  }

  // The files as the box's ``ui.attachments`` holds them — its ``change``
  // may bubble before it has copied them onto the native input.
  function nothing(form) {
    const files = uploader(form);
    return empty(form) && !(files && files.files && files.files.length);
  }

  function sync(form) {
    const off = nothing(form);
    form.toggleAttribute("data-empty", off);
    const send = form.querySelector("[data-bz-message-send]");
    if (!send) return;
    if (off) send.setAttribute("aria-disabled", "true");
    else send.removeAttribute("aria-disabled");
  }

  function syncAll(root) {
    if (!root || !root.querySelectorAll) return;
    if (root.matches && root.matches(BOX)) sync(root);
    root.querySelectorAll(BOX).forEach(sync);
  }

  function write(text, value) {
    text.value = value;
    text.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function count(form) {
    const text = field(form);
    const counter = form.querySelector("[data-bz-message-count]");
    if (text && counter) counter.textContent = text.value.length + " / " + text.maxLength;
  }

  // ── The microphone ──────────────────────────────────────────────

  // Where a box stands, said on the box and in words. ``phase``:
  // "starting", "listening", "error", or "" (at rest).
  function paint(form, phase, words, since) {
    const button = form.querySelector("[data-bz-voice]");
    const status = form.querySelector("[data-bz-voice-status]");
    if (phase) form.setAttribute("data-voice", phase);
    else form.removeAttribute("data-voice");
    const on = phase === "starting" || phase === "listening";
    if (button) button.setAttribute("aria-pressed", on ? "true" : "false");
    if (!status) return;
    const said = status.querySelector("[data-bz-voice-words]");
    const text = phase ? status.getAttribute("data-bz-say-" + (words || phase)) || "" : "";
    if (said && said.textContent !== text) said.textContent = text;
    const clock = status.querySelector("[data-bz-voice-time]");
    const seconds = since ? Math.floor((Date.now() - since) / 1000) : 0;
    if (clock) {
      clock.textContent = since
        ? Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0") : "";
    }
  }

  function repaint() {
    if (!voice) return;
    // A refresh may have replaced the box: the one that bears its id now.
    if (!voice.form.isConnected) {
      const now = voice.form.id && document.getElementById(voice.form.id);
      if (!now) { dropVoice(); return; }
      voice.form = now;
    }
    paint(voice.form, voice.phase, voice.phase, voice.since);
  }

  // The words come to rest; a last result may still arrive (``stop()``).
  function restVoice(one) {
    if (!one || one.phase === "") return;
    one.phase = "";
    clearInterval(one.timer);
    if (one.form.isConnected) paint(one.form, "");
  }

  // Over, and nothing it heard is written any more.
  function dropVoice() {
    const one = voice;
    if (!one) return;
    voice = null;
    restVoice(one);
    try { one.rec.abort(); } catch (_) { /* never started */ }
  }

  function voiceFailed(one, words) {
    restVoice(one);
    if (voice === one) voice = null;
    const form = one.form;
    if (!form.isConnected) return;
    paint(form, "error", words);
    setTimeout(function () {
      if (form.getAttribute("data-voice") === "error") paint(form, "");
    }, 5000);
  }

  // What was heard so far. Chrome on Android gives results that each
  // repeat all the previous ones: one that starts with what is already
  // heard replaces it instead of being added.
  function heardIn(results) {
    let heard = "";
    for (let i = 0; i < results.length; i++) {
      const piece = results[i][0].transcript.trim();
      if (!piece) continue;
      heard = piece.toLowerCase().startsWith(heard.toLowerCase())
        ? piece : heard + " " + piece;
    }
    return heard;
  }

  function startVoice(form) {
    const text = field(form);
    if (!text) return;
    dropVoice();
    const rec = new Recognition();
    const one = { rec: rec, form: form, phase: "starting", since: 0, timer: 0 };
    rec.lang = document.documentElement.lang || navigator.language;
    rec.continuous = true;
    rec.interimResults = true;
    const before = text.value.replace(/\s+$/, "");
    rec.onstart = function () {
      if (voice !== one || one.phase !== "starting") return;
      one.phase = "listening";
      one.since = Date.now();
      one.timer = setInterval(repaint, 500);
      repaint();
    };
    rec.onresult = function (event) {
      if (voice !== one) return; // sent or typed over since
      const target = field(one.form);
      const heard = heardIn(event.results);
      if (target && heard) write(target, before ? before + " " + heard : heard);
    };
    rec.onerror = function (event) {
      if (voice !== one || event.error === "aborted") return;
      const refused = event.error === "not-allowed" || event.error === "service-not-allowed"
        || event.error === "audio-capture";
      voiceFailed(one, refused ? "refused" : event.error === "no-speech" ? "silent" : "failed");
    };
    rec.onend = function () {
      restVoice(one);
      if (voice === one) voice = null;
    };
    voice = one;
    repaint();
    try { rec.start(); } catch (_) { voiceFailed(one, "failed"); }
  }

  document.addEventListener("keydown", function (e) {
    const text = e.target;
    if (!text.matches || !text.matches("[data-bz-message-field]")) return;
    const form = text.closest(BOX);
    if (!form) return;
    if (e.key === "Escape") {
      const stop = form.querySelector("[data-bz-message-stop]");
      if (stop && stop.offsetParent !== null && !e.isComposing) { e.preventDefault(); stop.click(); }
      return;
    }
    if (e.key === "Backspace" && !text.value) {
      const files = uploader(form);
      if (files && files.files && files.files.length) {
        e.preventDefault();
        files.removeFile(files.files[files.files.length - 1]);
      }
      return;
    }
    if (e.key !== "Enter" || e.shiftKey || e.isComposing || e.keyCode === 229) return;
    if (touch.matches) return; // the line breaks; the round button sends
    e.preventDefault();
    if (!busy(form) && !empty(form)) {
      form.requestSubmit(form.querySelector("[data-bz-message-send]"));
    }
  });

  document.addEventListener("input", function (e) {
    const form = e.target.closest && e.target.closest(BOX);
    if (!form || !e.target.matches("[data-bz-message-field]")) return;
    // A key struck (ours are not trusted): the hand takes over from the voice.
    if (e.isTrusted && voice && voice.form === form) dropVoice();
    count(form);
    sync(form);
  });

  // A file joined or removed: the attachments list says ``change``.
  document.addEventListener("change", function (e) {
    const form = e.target.closest && e.target.closest(BOX);
    if (form) setTimeout(function () { sync(form); });
  });

  // A value the app sets on load (a bound draft) or a box swapped in.
  document.addEventListener("DOMContentLoaded", function () { syncAll(document); });
  document.addEventListener("htmx:load", function (e) { syncAll(e.detail && e.detail.elt); });
  // A refresh of the box strips what only the browser knows.
  document.addEventListener("htmx:afterSettle", function () {
    if (voice && voice.phase) repaint();
  });

  // On a touch screen the round button leaves the focus where it was: the
  // keyboard neither closes and reopens on a send, nor opens after a dictation.
  document.addEventListener("mousedown", function (e) {
    const button = e.target.closest && e.target.closest("[data-bz-message-send]");
    if (button && touch.matches && button.closest(BOX)) e.preventDefault();
  });

  document.addEventListener("submit", function (e) {
    const form = e.target;
    if (!form.matches || !form.matches(BOX)) return;
    if (busy(form) || empty(form) || drafts.has(form) || form.classList.contains("htmx-request")) {
      e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }
    if (!form.hasAttribute("hx-post")) e.preventDefault();
  }, true);

  document.addEventListener("htmx:beforeSend", function (e) {
    const form = e.detail && e.detail.elt;
    if (!form || !form.matches || !form.matches(BOX)) return;
    dropVoice();
    const text = field(form);
    const files = uploader(form);
    const draft = { text: text ? text.value : "", echo: null,
                    files: files && files.files ? files.files.map(function (f) { return f.file; }) : [] };
    drafts.set(form, draft);
    if (form.hasAttribute("data-bz-echo")) draft.echo = echo(form, draft.text.trim());
    if (text) write(text, "");
    if (files && files.clear) files.clear();
    const active = document.activeElement;
    if (text && active && form.contains(active) && (!touch.matches || active === text)) text.focus();
  });

  // The message as the thread will show it, added now: the server's own
  // markup (a ``<template>`` in the box) with the words put in.
  function echo(form, words) {
    const mould = form.querySelector("template[data-bz-message-echo]");
    if (!mould || !words || !$bz._echoMessage) return null;
    const node = mould.content.firstElementChild.cloneNode(true);
    const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) {
      if (walk.currentNode.data === "{}") { walk.currentNode.data = words; break; }
    }
    for (const el of [node, ...node.querySelectorAll("*")]) {
      el.removeAttribute("id");
      el.removeAttribute("bz-id");
    }
    node.setAttribute("data-bz-echoed", "");
    return $bz._echoMessage(node) ? node : null;
  }

  // The thread's refresh draws the real one over it; nothing did: it goes.
  function dropEcho(node) {
    if (node && node.isConnected && node.hasAttribute("data-bz-echoed")) node.remove();
  }

  document.addEventListener("htmx:afterRequest", function (e) {
    const form = e.detail && e.detail.elt;
    if (!form || !form.matches || !form.matches(BOX)) return;
    const draft = drafts.get(form);
    drafts.delete(form);
    if (!draft) return;
    if (e.detail.successful) {
      if (draft.echo) setTimeout(dropEcho, 400, draft.echo);
      return;
    }
    dropEcho(draft.echo);
    const text = field(form);
    if (text && !text.value) write(text, draft.text);
    const files = uploader(form);
    if (files && draft.files.length && !(files.files && files.files.length)) {
      files.handleFiles(draft.files);
    }
  });

  document.addEventListener("click", function (e) {
    const target = e.target.closest ? e.target : null;
    const stop = target && target.closest("[data-bz-message-stop]");
    const asked = stop && stop.closest(BOX);
    if (asked) {
      // Pressed, and it shows: the server's answer takes the mark away with
      // the button, the delay is for a stop it did not follow.
      asked.setAttribute("data-stopping", "");
      setTimeout(function () { asked.removeAttribute("data-stopping"); }, 3000);
      return;
    }
    const button = target && target.closest("[data-bz-voice]");
    const form = button && Recognition && button.closest(BOX);
    if (!form) return;
    if (voice && voice.form === form && voice.phase) {
      const one = voice;
      restVoice(one); // off at once; its last words still come
      try { one.rec.stop(); } catch (_) { dropVoice(); }
      return;
    }
    startVoice(form);
  });

  document.addEventListener("dragover", function (e) {
    const form = e.target.closest && e.target.closest(BOX);
    if (form) e.preventDefault(); // a file dropped here never replaces the page
  });

  // The files themselves join through the box's ``ui.attachments``.
  document.addEventListener("drop", function (e) {
    const form = e.target.closest && e.target.closest(BOX);
    if (form) e.preventDefault();
  });
})();
