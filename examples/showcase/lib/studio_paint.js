// studio_paint.js — paints the showcase with the theme the Studio store holds.
//
// An anywidget front-end module (AFM), hosted by Bretzel. Every knob is a
// trait bound to a `Studio` ClientState field: an identity picked in the
// top bar or a colour moved in /studio fires `change:<knob>`, and the page
// is repainted here, in the browser, with no request.
//
// It writes ONE injected <style>, `:root { … }` and `.dark { … }`, appended
// at the end of <head> — after the theme's, so at equal specificity it
// wins, and the cascade keeps `.dark` working (an inline style on <html>
// would beat it).

// The mirror of the colours the server generates. `R` and `N` are the
// framework's own rules (`bridges.STEP_RULES`, `neutrals.NEUTRAL_STEPS`),
// received as traits: no threshold is written here.
// `test_the_studio_measures_text_steps_like_the_server` holds the outputs
// equal; `test_foreground_algebra_is_mirrored` holds the foreground's
// numbers equal to `palette.py`'s.
export function mirror(R, N) {
  // ── The foreground: `palette.resolve_color_pair` ───────────────────
  const toHls = function (r, g, b) {
    r /= 255; g /= 255; b /= 255;
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    const l = (mx + mn) / 2;
    let h = 0, s = 0;
    if (mx !== mn) {
      const d = mx - mn;
      s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
      if (mx === r) h = (g - b) / d + (g < b ? 6 : 0);
      else if (mx === g) h = (b - r) / d + 2;
      else h = (r - g) / d + 4;
      h /= 6;
    }
    return [h, l, s];
  };
  const toRgb = function (h, l, s) {
    if (s === 0) { const v = Math.round(l * 255); return [v, v, v]; }
    const q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
    const f = function (t) {
      if (t < 0) t += 1;
      if (t > 1) t -= 1;
      if (t < 1 / 6) return p + (q - p) * 6 * t;
      if (t < 1 / 2) return q;
      if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
      return p;
    };
    return [Math.round(f(h + 1 / 3) * 255), Math.round(f(h) * 255),
            Math.round(f(h - 1 / 3) * 255)];
  };
  const lum = function (r, g, b) {
    const ch = function (v) {
      v /= 255;
      return v <= 0.03928 ? v / 12.92
                          : Math.pow((v + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b);
  };
  const fg = function (hex) {
    const m = /^#([0-9a-f]{6})$/i.exec(String(hex || '').trim());
    if (!m) return '';
    const n = parseInt(m[1], 16);
    const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    const hls = toHls(r, g, b);
    const baseL = lum(r, g, b) > 0.179 ? 0.08 : 0.96;
    const baseS = Math.min(hls[2] * 0.12, 0.08);
    // Mirror of ``palette._readable_fg``: the tint BACKS OFF until AA
    // (4.5) is cleared, and we stop at the first sufficient step.
    const extreme = baseL < 0.5 ? 0 : 1;
    let out = [0, 0, 0];
    for (let step = 0; step <= 5; step++) {
      const t = step / 5;
      out = toRgb(hls[0], baseL + (extreme - baseL) * t, baseS * (1 - t));
      const la = lum(r, g, b), lb = lum(out[0], out[1], out[2]);
      const hi = Math.max(la, lb), lo = Math.min(la, lb);
      if ((hi + 0.05) / (lo + 0.05) >= 4.5) break;
    }
    return '#' + out.map(function (v) {
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
  };

  // ── The generated steps: `bridges` and `neutrals` ───────────────────
  const hexRgb = function (hex) {
    const n = parseInt(String(hex).replace('#', ''), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  };
  const mix = function (a, b, pct) {
    const part = pct / 100;
    return a.map(function (x, i) { return Math.round(part * x + (1 - part) * b[i]); });
  };
  const ratio = function (a, b) {
    const la = lum(a[0], a[1], a[2]), lb = lum(b[0], b[1], b[2]);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  };
  const lin = function (v) { const c = v / 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  const oklab = function (c) {
    const r = lin(c[0]), g = lin(c[1]), b = lin(c[2]);
    const l = Math.pow(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 1 / 3);
    const m = Math.pow(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b, 1 / 3);
    const s = Math.pow(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b, 1 / 3);
    return [0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s];
  };
  const dist = function (a, b) {
    const x = oklab(a), y = oklab(b);
    return 100 * Math.sqrt(Math.pow(x[0] - y[0], 2) + Math.pow(x[1] - y[1], 2) + Math.pow(x[2] - y[2], 2));
  };
  const worst = function (grounds, f) { return Math.min.apply(null, grounds.map(f)); };
  const least = function (start, ceiling, reads) {
    for (let p = start; p <= ceiling; p++) if (reads(p)) return p;
    return ceiling;
  };
  const textPct = function (src, text, grounds, base, target) {
    for (let p = base; p >= R.text_floor; p -= R.text_down) {
      const m = mix(src, text, p);
      if (worst(grounds, function (g) { return ratio(m, g); }) >= target) return p;
    }
    return R.text_floor;
  };
  // A colour's doses in this mode's colours: bridges.step_percentages.
  const measure = function (srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex) {
    const src = hexRgb(srcHex), text = hexRgb(textHex), surface = hexRgb(surfaceHex), muted = hexRgb(mutedHex);
    const grounds = [hexRgb(pageHex), surface, hexRgb(interfaceHex)];
    const B = R.base, d = {};
    const wash = function (p) { return mix(src, surface, p); };
    const seen = function (t) { return function (p) { return worst(grounds, function (g) { return dist(wash(p), g); }) >= t; }; };
    const after = function (prev) { return function (p) { return dist(wash(p), wash(prev)) >= R.apart; }; };
    const ring = function (t) { return function (p) { return worst(grounds, function (g) { return dist(mix(src, g, p), g); }) >= t; }; };
    d.bg = least(B.pct_bg, R.ceiling, seen(R.from_ground));
    d.bg_hover = least(Math.max(B.pct_bg_hover, d.bg + R.gap), R.ceiling, after(d.bg));
    d.bg_active = least(Math.max(B.pct_bg_active, d.bg_hover + R.gap), R.ceiling, after(d.bg_hover));
    d.border = least(B.pct_border, R.ceiling, seen(R.border));
    d.border_hover = least(Math.max(B.pct_border_hover, d.border + R.gap), R.ceiling, after(d.border));
    // The mark: the most colour, from the border down to the wash, that
    // keeps the line's ink readable on it (bridges._MARK_INK).
    d.mark = d.bg;
    for (let m = d.border; m >= d.bg; m--) {
      if (ratio(text, wash(m)) >= R.mark_ink.text && ratio(muted, wash(m)) >= R.mark_ink.muted) { d.mark = m; break; }
    }
    d.focus = least(B.pct_focus, R.ceiling, ring(R.ring));
    d.focus_soft = least(B.pct_focus_soft, R.ceiling, ring(R.soft_ring));
    d.solid_hover = B.pct_solid_hover; d.solid_hover_to = 'text';
    const toward = [['text', text], ['surface', surface]];
    const label = hexRgb(fg(srcHex)), moves = [];
    for (let k = 0; k < toward.length; k++) {
      for (let q = B.pct_solid_hover; q >= R.floor; q--) {
        const there = mix(src, toward[k][1], q);
        if (dist(there, src) >= R.apart) { moves.push([q, toward[k][0], there]); break; }
      }
    }
    const move = moves.find(function (m) { return ratio(label, m[2]) >= R.on_solid; }) || moves[0];
    if (move) { d.solid_hover = move[0]; d.solid_hover_to = move[1]; }
    const onText = grounds.concat([wash(d.bg)]);
    d.text = textPct(src, text, onText, R.text_base.pct_text, R.text_targets.pct_text);
    d.muted = textPct(src, text, onText, Math.max(R.text_base.pct_muted, d.text), R.text_targets.pct_muted);
    return d;
  };
  // Remembered per input: a repaint that moves no colour (a radius, the
  // spacing) measures nothing, and a named step reuses its bridge's.
  const measured = {};
  const doses = function (srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex) {
    const key = [srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex].join();
    if (!measured[key]) measured[key] = measure(srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex);
    return measured[key];
  };
  const decl = function (name, src, pct, to) { return name + ':color-mix(in srgb, ' + src + ' ' + pct + '%, ' + to + ');'; };
  const S = 'var(--color-surface)', T = 'var(--color-text)';
  // The declarations of a colour's bridge.
  const steps = function (srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex) {
    const d = doses(srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex), v = 'var(--bz-src)';
    return decl('--bz-bg', v, d.bg, S) + decl('--bz-bg-hover', v, d.bg_hover, S)
      + decl('--bz-bg-active', v, d.bg_active, S) + decl('--bz-border', v, d.border, S)
      + decl('--bz-border-hover', v, d.border_hover, S) + decl('--bz-focus', v, d.focus, 'transparent')
      + decl('--bz-focus-soft', v, d.focus_soft, 'transparent')
      + decl('--bz-solid-hover', v, d.solid_hover, 'var(--color-' + d.solid_hover_to + ')')
      + decl('--bz-text-muted', v, d.muted, T) + decl('--bz-text', v, d.text, T);
  };
  // A vivid colour's named steps: bridges.wash_lines.
  const wash = function (name, srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex) {
    const d = doses(srcHex, textHex, pageHex, surfaceHex, interfaceHex, mutedHex), v = 'var(--color-' + name + ')';
    return decl('--color-' + name + '-wash', v, d.bg, S) + decl('--color-' + name + '-wash-hover', v, d.bg_hover, S)
      + decl('--color-' + name + '-edge', v, d.border, S) + decl('--color-' + name + '-ring', v, d.focus, 'transparent')
      + decl('--color-' + name + '-mark', v, d.mark, S);
  };
  // The neutral steps: neutrals.neutral_percentages.
  const neutralDoses = function (textHex, mutedHex, pageHex, surfaceHex, interfaceHex) {
    const hexes = { text: hexRgb(textHex), muted: hexRgb(mutedHex) }, surface = hexRgb(surfaceHex);
    const grounds = [hexRgb(pageHex), surface, hexRgb(interfaceHex)], found = {};
    N.forEach(function (row) {
      const step = row[0], src = hexes[row[1]], rule = row[3], target = row[4];
      let start = row[2], reads;
      if (rule === 'seen') {
        reads = function (p) { return worst(grounds, function (g) { return dist(mix(src, g, p), g); }) >= target; };
      } else if (rule === 'read') {
        reads = function (p) { return worst(grounds, function (g) { return ratio(mix(src, g, p), g); }) >= target; };
      } else {
        const before = found[rule.slice(6)];
        start = Math.max(start, before + R.gap);
        reads = function (p) { return dist(mix(src, surface, p), mix(src, surface, before)) >= target; };
      }
      found[step] = least(start, R.neutral_ceiling, reads);
    });
    return found;
  };
  const neutrals = function (textHex, mutedHex, pageHex, surfaceHex, interfaceHex) {
    const found = neutralDoses(textHex, mutedHex, pageHex, surfaceHex, interfaceHex);
    return N.map(function (row) {
      return decl('--color-' + row[0], 'var(--color-' + row[1] + ')', found[row[0]], 'transparent');
    }).join('');
  };

  return { fg, doses, steps, wash, neutralDoses, neutrals };
}

// The sheet, from the knobs as they stand.
function sheet(model, m) {
  const get = (name) => model.get(name);
  // The text, the three grounds a dose is measured against, and the
  // muted text a mark keeps readable.
  const grounds = (p) => ["text", "background", "surface", "interface", "muted"].map((k) => get(p + k));
  // Every colour writes its PAIR, the background AND its foreground: the
  // foreground computed at startup would otherwise stay, and a light
  // colour would carry white text.
  const pairs = (p) => get("colors").map((name) =>
    `--color-${name}:${get(p + name)};--color-${name}-foreground:${m.fg(get(p + name))};`).join("");
  // The neutral steps and the vivid colours' named steps, in this mode's
  // own colours (``tokens.GENERATED_COLOR_NAMES``).
  const generated = (p) => m.neutrals(get(p + "text"), get(p + "muted"), get(p + "background"),
                                      get(p + "surface"), get(p + "interface"))
    + get("washes").map((name) => m.wash(name, get(p + name), ...grounds(p))).join("");
  // One rule per stepped colour, in this mode's own colours.
  const stepped = (p, scope) => get("stepped").map((name) =>
    `${scope}.bz-c-${name}{${m.steps(get(p + name), ...grounds(p))}}`).join("");
  const shape = get("shapes").map(([family, knob]) => `--radius-${family}:${get(knob)}rem;`).join("");
  // The stroke: a single base, the two steps derive from it in the
  // theme's own `calc()`.
  return ":root{" + pairs("") + generated("")
    + `--spacing:${get("spacing")}rem;--bz-space-box:${get("space_box")}rem;`
    + `--bz-space-gap:${get("space_gap")}rem;` + shape
    + `--bz-stroke:${get("stroke")}px;--font-sans:${get("font")};`
    + "}.dark{" + pairs("d_") + generated("d_") + "}"
    + stepped("", "") + stepped("d_", ".dark ");
}

// A setting saved before the shipped theme moved would repaint every page
// with a theme that no longer exists: when the fingerprint kept beside the
// store differs, every knob goes back to the shipped value, once. Kept
// beside the store, not in it: every store field is a knob the export
// carries. Wrapped, because a private window may refuse storage.
function upgrade(model) {
  try {
    const fingerprint = model.get("fingerprint");
    if (localStorage.getItem("bz-studio-shipped") === fingerprint) return;
    for (const [knob, value] of Object.entries(model.get("shipped"))) model.set(knob, value);
    model.save_changes();
    localStorage.setItem("bz-studio-shipped", fingerprint);
  } catch (e) { /* no storage: the store keeps what it has */ }
}

export default {
  initialize({ model }) {
    const m = mirror(model.get("rules"), model.get("neutrals"));
    // The foreground mirror, for the probe that compares it with the
    // server's (`tests/probes/probe_foreground_mirror.py`).
    window.bzFg = m.fg;
    upgrade(model);
    let style = document.getElementById("bz-studio");
    if (!style) {
      style = document.createElement("style");
      style.id = "bz-studio";
      document.head.appendChild(style);
    }
    const paint = () => { style.textContent = sheet(model, m); };
    paint();
    // Every knob is a trait: a write anywhere repaints. The listeners go
    // with the model.
    for (const knob of Object.keys(model.get("shipped"))) {
      model.on(`change:${knob}`, paint);
    }
  },
};
