/* carousel.js — the Carousel component's shared scope.
 *
 * The scrolling is **CSS scroll-snap**, not a translateX driven from
 * here: the track is an `overflow-x-auto snap-x snap-mandatory`
 * container and each slide carries `snap-start`. That choice decides
 * this whole file.
 *
 * What the browser does, and what we therefore do not write: the touch
 * swipe with its inertia and its rubber-banding, the wheel scroll, the
 * keyboard, and the snapping itself. Two things are left here — going
 * to an index, and reading the index from the scroll position.
 *
 * That index is held TWICE, on purpose:
 *
 * - ``_selected``, the slide the carousel is on or gliding to. The dots,
 *   the arrows and ``next``/``prev`` read it. It moves at the click, and
 *   live under a finger: an indicator that waits for the glide to end
 *   answers the gesture half a second late.
 * - the value (``_read()``/``_write()``), published once the track has
 *   settled: on a server-bound value, every write leaves as a ``change``.
 *
 *   bz-data="{...$bz.carousel.scope, value: 0, _selected: 0, _geom: 0,
 *             _track: null, _read(){…}, _write(v){…}}"
 *
 * ``_track`` is captured at the root's ``bz-init``
 * (`_track = $refs.bztrack`): a scope method has **no** access to
 * ``$refs``, only directives do (same constraint as Slider, cf. its
 * docstring).
 *
 * ⚠️ **All the geometry is READ from the DOM, never computed.** The
 * stride comes from the real gap between two slides, the bound from
 * ``scrollWidth - clientWidth``. That is what makes a responsive
 * ``per_view`` (`{"base": 1, "md": 3}`) free: the JS has no breakpoint
 * to know, it measures what CSS decided.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});

  //: The silence after the last scroll event before considering the
  //: position settled. Without that delay, a smooth scroll from 0 to 3
  //: would publish 1 then 2 on the way — and on a server-bound
  //: ``value``, every intermediate value would leave as a ``change``.
  const SETTLE_MS = 120;

  $bz.carousel = {
    scope: {
      // ── Geometry ─────────────────────────────────────────────────
      // METHODS, never getters: ``scope.absorb`` invokes each key at
      // registration and would freeze a getter on its first value (cf.
      // traps.md).
      _step() {
        const t = this._track;
        if (!t || !t.children.length) return 0;
        const a = t.children[0];
        // The gap between TWO slides, not the width of one: it
        // includes the gap, so it stays right whatever the theme's
        // spacing.
        if (t.children.length > 1) {
          return (
            t.children[1].getBoundingClientRect().left -
            a.getBoundingClientRect().left
          );
        }
        return a.getBoundingClientRect().width;
      },
      _maxIndex() {
        // ``void this._geom`` is NOT dead: it is the read that
        // REGISTERS the reactive dependency of everything that
        // measures. A DOM measurement is not a signal — without that
        // link, a ``bz-attr:disabled="_atEnd()"`` evaluates once at scan
        // time, with that instant's layout, and is never re-read.
        // Hydrated before the Tailwind sheet applies, the track is not
        // yet ``flex``, so ``scrollWidth === clientWidth``, so the bound
        // is 0, so BOTH arrows are disabled — and ``disabled:opacity-0``
        // erases them: no arrow at the first visit, all of them on
        // refresh. Cf. ``_observeGeom`` for what
        // moves this signal.
        void this._geom;
        // ``_step()`` already returns 0 with no track, so this test
        // covers both cases — and ``_geomIndex`` just below leans on the
        // same property. Doubling the guard here would suggest the two
        // neighbours disagree.
        const step = this._step();
        if (!step) return 0;
        const t = this._track;
        return Math.max(0, Math.round((t.scrollWidth - t.clientWidth) / step));
      },
      _geomIndex() {
        const step = this._step();
        // ``max(0, …)``: Safari's rubber-band reads a negative scrollLeft,
        // and the ``-0`` it rounds to is not ``Object.is`` 0 — every bounce
        // would re-run the dots' effects for nothing.
        return step ? Math.max(0, Math.round(this._track.scrollLeft / step)) : 0;
      },

      // ── What makes the measurement re-evaluable ──────────────────
      // Called from a ``bz-effect`` carried by the TRACK, and most
      // certainly not from the root's ``bz-init``: ``bz-init`` is
      // one-shot per NODE (``el._bzInitDone``), yet idiomorph morphs IN
      // PLACE — the root's node survives, so the hook does not run
      // again, so the slides added by a morph would never be observed. A
      // ``bz-effect`` is thrown away and redone at every rescan, which
      // re-observes the current set with nothing more to write.
      // (``ui.carousel`` + ``ui.each`` inside a refreshed zone is the
      // component's number-one use case: that path is not a corner.)
      //
      // It must NOT join the root's effect, which already depends on
      // ``_geom`` through ``_syncFromValue`` → ``_maxIndex``: the bump
      // of the observer's first report would relaunch it, which would
      // re-wire the observer, which would report again — a loop.
      //
      // Why a ResizeObserver and not a ``window.resize``: the bound
      // moves without the window moving. A responsive ``per_view``
      // changes the SLIDES' width at a breakpoint; a carousel hydrated
      // in a collapsed panel measures zero until it opens; a stylesheet
      // arriving after the scan turns the track from ``block`` to
      // ``flex``. All three show on an observed box, none goes through a
      // window event.
      //
      // ONE slide is observed in addition to the track, and one is
      // enough: they all carry the SAME class string (``slide_class`` is
      // composed once on the Python side then applied to each), so they
      // change size together. The first is a faithful witness of the
      // group; observing the other eighty would bring no extra
      // information.
      _observeGeom() {
        const t = this._track;
        if (!t) return;
        // The observer is filed on the OBSERVED node, not on the scope
        // — the same choice as ``$bz._tick`` with ``el._bzTickId``, and
        // for the same reason: its lifetime is the track's, so a
        // detached track takes its observer with it. On the scope, it
        // would outlive its subject.
        //
        // Filing it there ALSO avoids a loop: this method runs in an
        // effect, and a scope field written from an effect that reads it
        // would call itself endlessly (an undeclared field becomes a
        // signal at the first write — cf. ``scope.js``). A node
        // property is not reactive, so nothing relaunches.
        if (t._bzGeomRo) t._bzGeomRo.disconnect();
        const self = this;
        // Bumping a counter rather than publishing the measurement:
        // the measurement stays read at the moment it is needed (a
        // single source), the signal only says "read again". No loop
        // possible — what the effect writes behind it (``disabled``, so
        // an opacity) changes no box.
        const ro = new ResizeObserver(function () {
          self._geom = self._geom + 1;
        });
        ro.observe(t);
        if (t.children[0]) ro.observe(t.children[0]);
        t._bzGeomRo = ro;
      },

      // ── Bounds — the arrows' disabled state ──────────────────────
      // Reading ``_selected`` registers the reactive dependency (it is
      // what moves); the BOUND, for its part, comes from the geometry —
      // so no per_view or breakpoint computation.
      _atStart() {
        return this._selected <= 0;
      },
      _atEnd() {
        return this._selected >= this._maxIndex();
      },

      // "Reduce motion": the track jumps to the slide. ``scrollTo``'s
      // ``smooth`` ignores the system setting; the CSS rule that zeroes
      // every transition does not reach it.
      _glide() {
        return $bz.helpers.prefersReducedMotion() ? "auto" : "smooth";
      },

      // ── Navigation ───────────────────────────────────────────────
      // The VALUE is not written here: the settle publishes it once the
      // track rests. Writing it on both sides would make it diverge from
      // what the user sees as soon as a finger interrupts the glide.
      goTo(i) {
        if (!this._track) return;
        const n = Math.max(0, Math.min(this._maxIndex(), Number(i) || 0));
        this._glideTo(n, this._glide());
      },
      // From ``_selected``: a second click during a glide goes one slide
      // further than the first click's target.
      //
      // ``next`` / ``prev`` LOOP, and it does not contradict arrows
      // that stop: the arrows are disabled at the edges, so they never
      // arrive here at the end. What arrives here at the end is the
      // autoplay — and a rotation that stops is no longer a rotation.
      next() {
        const cur = this._selected;
        this.goTo(cur >= this._maxIndex() ? 0 : cur + 1);
      },
      prev() {
        const cur = this._selected;
        this.goTo(cur <= 0 ? this._maxIndex() : cur - 1);
      },

      // The one place a glide starts. ``_selected`` takes the target
      // NOW; ``_bzAim`` (the target, in pixels) tells ``_onScroll`` that
      // the positions crossed on the way are not destinations — without
      // it the dot falls back to the start slide at the first scroll
      // event, then comes back. ``_bzAimGap`` is the closest the track
      // has come to it.
      //
      // Glide state lives on the TRACK, like ``_bzGeomRo``, never in the
      // scope: this also runs from the root's effect (``_syncFromValue``),
      // a node property is not a signal so writing it relaunches nothing,
      // and an undeclared scope field resolves up the scope chain — a
      // carousel nested in another's slide would share its parent's.
      _glideTo(n, behavior) {
        const t = this._track;
        const dest = Math.min(n * this._step(), t.scrollWidth - t.clientWidth);
        this._selected = n;
        t._bzAim = dest;
        t._bzAimGap = Math.abs(t.scrollLeft - dest);
        t.scrollTo({ left: dest, behavior: behavior });
      },

      // ── The position → state bridge ──────────────────────────────
      // Live, ``_selected`` follows the position: under a finger the dot
      // changes as the slide crosses the middle, not after the release.
      // During a glide it keeps the target — until the position moves
      // AWAY from it. A glide only ever closes in, so a step back means
      // a hand took over (or the glide went nowhere and this is the next
      // gesture), and the indicator follows the position again.
      _onScroll() {
        const t = this._track;
        if (!t) return;
        if (t._bzAim != null) {
          const gap = Math.abs(t.scrollLeft - t._bzAim);
          if (gap > t._bzAimGap + 1) t._bzAim = null;
          else t._bzAimGap = Math.min(t._bzAimGap, gap);
        }
        if (t._bzAim == null) this._selected = this._geomIndex();
        clearTimeout(t._bzSettle);
        t._bzSettle = setTimeout(() => {
          t._bzAim = null;
          const i = this._geomIndex();
          this._selected = i;
          if (Number(this._read()) !== i) this._write(i);
        }, SETTLE_MS);
      },

      // ── The state → position bridge ──────────────────────────────
      // Called from the root's ``bz-effect``: reading ``_read()``
      // registers the dependency, so an EXTERNAL writer (a binding
      // driven elsewhere, a `.set(i)`) scrolls the track.
      //
      // The ``!==`` guard is what stops the loop with ``_onScroll``, and
      // it is enough: during a smooth scroll, the published position
      // ends up equalling the target, the effect relaunches, finds no
      // gap any more, and does not call ``scrollTo`` a second time.
      _syncFromValue() {
        const t = this._track;
        if (!t) return;
        const target = Math.max(
          0,
          Math.min(this._maxIndex(), Number(this._read()) || 0)
        );
        if (this._geomIndex() === target) return;
        // The very first snap is INSTANT: a carousel rendered at
        // value=2 must show on slide 2, not scroll from 0 under the
        // user's eyes on load.
        const behavior = t._bzBooted ? this._glide() : "auto";
        t._bzBooted = true;
        this._glideTo(target, behavior);
      },

      // ── Autoplay ─────────────────────────────────────────────────
      // A single gesture from the user and the rotation stops, for
      // good. No resumption after a delay: a content that starts moving
      // again while you are reading it is the number-one accessibility
      // complaint about carousels. No pause on hover either — it does
      // not exist on a coarse pointer.
      //
      // ``still`` is a SIGNAL declared in the ``bz-data`` (not a field
      // set on the fly): it is the root's effect that reads it, as
      // ``$bz._tick($el, !still, ms)``, and an undeclared field would
      // never relaunch that effect — the autoplay would run forever.
      _touch() {
        if (!this.still) this.still = true;
      },
    },
  };
})();
