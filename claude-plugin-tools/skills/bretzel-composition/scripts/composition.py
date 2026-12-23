"""Measure a page's composition in a real browser, light and dark.

    py composition.py http://127.0.0.1:8000/ [--size 1440x900] [--out shots]
                      [--source mockups/screen.py ...]

What `bretzel probe` does not look at, measured rather than eyeballed
(the probe already judges the bottoms of a row, a stretched panel left
empty, a table against its rows and its toolbar, and the size steps of a
panel):

1. table     — each header sits on the side of its column's values;
2. spill     — no control sticks out of the panel that holds it;
3. grammar   — in the page column: five text sizes at most (12 px labels
               aside), one solid button, every block on the same two
               edges, more air between sections than inside panels;
4. contrast  — every text reads on the surface under it (3:1 at least),
               in both modes;
5. source    — the page code writes no colour and no text size of its own
               (they belong to the theme).

Prints one line per finding with the fix, and writes the two screenshots.
Exit status 1 when something is found. Needs Playwright (`bretzel[probe]`).
"""

from __future__ import annotations

import argparse
import contextlib
import re
import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

MEASURE = r"""
() => {
  const canvas = document.createElement('canvas'); canvas.width = canvas.height = 1;
  const g = canvas.getContext('2d', {willReadFrequently: true});
  const rgba = s => { g.clearRect(0, 0, 1, 1); g.fillStyle = '#000'; g.fillStyle = s; g.fillRect(0, 0, 1, 1);
    const d = g.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const VW = innerWidth, VH = innerHeight;
  // shown = seen by the eye. What sits in a screen-reader-only box (1 px,
  // clipped) keeps its own size, so the whole ancestry is looked at.
  const srOnly = new Map();
  const clipped = e => { if (!e || e.nodeType !== 1) return false; if (srOnly.has(e)) return srOnly.get(e);
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    const own = (r.width <= 2 && r.height <= 2 && cs.overflow !== 'visible')
      || (cs.clip && cs.clip !== 'auto') || (cs.clipPath || '').startsWith('inset(50%');
    const v = own || clipped(e.parentElement); srOnly.set(e, v); return v; };
  const shown = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if (clipped(e)) return false;
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0.05; };
  const label = e => (e.innerText || e.getAttribute('aria-label') || e.tagName).trim().replace(/\s+/g, ' ').slice(0, 40);
  const CONTROL = 'button, input, select, textarea, a[href], label, [role=button], [role=combobox], [role=radio], [role=checkbox], [role=tab]';
  const isSurface = e => {
    if (!shown(e) || e.closest('svg') || e.matches(CONTROL) || e.closest(CONTROL)) return false;
    const r = e.getBoundingClientRect();
    if (r.height < 48 || r.width < 120 || (r.width > VW * 0.95 && r.height > VH * 0.9)) return false;
    const cs = getComputedStyle(e);
    const bg = rgba(cs.backgroundColor)[3] > 0.05 || cs.backgroundImage !== 'none';
    const border = parseFloat(cs.borderTopWidth) > 0 && rgba(cs.borderTopColor)[3] > 0.1;
    return bg || border;
  };
  const all = [...document.body.querySelectorAll('*')];
  const surfaces = all.filter(isSurface);
  const round = v => Math.round(v * 10) / 10;
  const out = {tables: [], contrast: [], spill: [], grammar: null};

  // 1. Tables: each header on the side of its column's values.
  for (const t of document.querySelectorAll('table')) {
    if (!shown(t)) continue;
    const head = t.querySelector('thead tr'), rows = [...t.querySelectorAll('tbody tr')].filter(shown);
    if (!head || !rows.length) continue;
    // a header sits on the side of its column's values (figures to the right)
    const side = e => { const a = getComputedStyle(e).textAlign; return a === 'right' || a === 'end' ? 'droite' : a === 'center' ? 'centre' : 'gauche'; };
    const cells = [...rows[0].children], heads = [...head.children];
    const misaligned = heads.map((h, i) => cells[i] && h.textContent.trim() && side(h) !== side(cells[i])
      ? `${h.textContent.trim()} (en-tête à ${side(h)}, valeurs à ${side(cells[i])})` : null).filter(Boolean);
    if (misaligned.length) out.tables.push({table: label(head), misaligned});
  }

  // 2. Spill: a control sticks out of the panel that holds it (cut off when
  // the panel clips, or hanging over its edge).
  for (const c of document.querySelectorAll('button, input, select, textarea, [role=combobox]')) {
    if (!shown(c)) continue;
    const holder = surfaces.filter(s => s.contains(c)).sort((a, b) => b.contains(a) ? 1 : -1)[0];
    if (!holder) continue;
    const r = c.getBoundingClientRect(), h = holder.getBoundingClientRect();
    const over = Math.max(h.left - r.left, r.right - h.right, h.top - r.top, r.bottom - h.bottom);
    if (over > 1) out.spill.push({control: label(c), panel: label(holder), over: round(over)});
  }

  // 3. Grammar of the page column: the stack that holds the page title.
  const h1 = [...document.querySelectorAll('h1')].find(shown);
  let column = h1 && h1.parentElement;
  while (column && !([...column.children].filter(shown).length >= 3
         && column.getBoundingClientRect().width >= VW * 0.5)) column = column.parentElement;
  if (column) {
    const cs = getComputedStyle(column), cr = column.getBoundingClientRect();
    const left = cr.left + parseFloat(cs.paddingLeft), right = cr.right - parseFloat(cs.paddingRight);
    const blocks = [...column.children].filter(shown);
    const g = {sizes: {}, solids: [], edges: [], section: null, inner: null};
    // text sizes (charts drawn in svg are not counted)
    for (const e of column.querySelectorAll('*')) {
      if (!shown(e) || e.closest('svg')) continue;
      if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      const size = Math.round(parseFloat(getComputedStyle(e).fontSize));
      // the small-label tier (badges, a breadcrumb, 12 px and under) is not counted
      if (size > 12 && !(size in g.sizes)) g.sizes[size] = label(e);
    }
    // solid buttons: the accent spent on more than one action
    for (const b of column.querySelectorAll('button, a')) {
      if (shown(b) && b.classList.contains('bg-(--bz-solid)') && !b.classList.contains('rounded-box')
          && !b.closest('[role=radiogroup], [role=group], [role=tablist]')) g.solids.push(label(b));
    }
    // the two alignment lines
    for (const b of blocks) {
      const r = b.getBoundingClientRect();
      if (Math.abs(r.left - left) > 2) g.edges.push({block: label(b), side: 'gauche', off: round(r.left - left)});
      else if (r.width > (right - left) * 0.5 && Math.abs(r.right - right) > 2)
        g.edges.push({block: label(b), side: 'droit', off: round(r.right - right)});
    }
    // air between sections against the gaps inside the panels
    const gaps = rs => { const v = []; for (let i = 1; i < rs.length; i++) { const d = rs[i].top - rs[i - 1].bottom; if (d > 0.5) v.push(d); } return v; };
    const sectionGaps = gaps(blocks.map(b => b.getBoundingClientRect()));
    const inner = [];
    for (const s of surfaces) if (column.contains(s)) for (const e of s.querySelectorAll('*')) {
      const kids = [...e.children].filter(shown).map(k => k.getBoundingClientRect());
      if (kids.length >= 2 && kids.every((k, i) => i === 0 || k.top >= kids[i - 1].bottom - 1)) inner.push(...gaps(kids));
    }
    inner.sort((a, b) => a - b);
    g.section = sectionGaps.length ? round(Math.min(...sectionGaps)) : null;
    g.inner = inner.length ? round(inner[Math.floor(inner.length / 2)]) : null;
    out.grammar = g;
  }

  // 4. Contrast: each text on the surface under it.
  const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const over = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3]));
  const seen = new Set();
  for (const e of all) {
    if (!shown(e) || e.closest('svg') || e.matches('input, textarea, select, option') || e.closest('[aria-disabled=true], :disabled')) continue;
    const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    let chain = [], node = e, gradient = false;
    while (node && node.nodeType === 1) { chain.push(node); node = node.parentElement; }
    let bg = rgba(getComputedStyle(document.documentElement).backgroundColor);
    bg = bg[3] < 0.5 ? [255, 255, 255, 1] : bg;
    let base = bg.slice(0, 3);
    for (const a of chain.reverse()) { const cs = getComputedStyle(a);
      // an opaque colour hides what is under it; a gradient painted on top cannot be measured
      const c = rgba(cs.backgroundColor);
      if (c[3] > 0) { base = over(c, base); if (c[3] >= 1) gradient = false; }
      if (cs.backgroundImage.includes('gradient')) gradient = true; }
    if (gradient) continue;
    let opacity = 1; for (let a = e; a && a.nodeType === 1; a = a.parentElement) opacity *= +getComputedStyle(a).opacity;
    const fg = rgba(getComputedStyle(e).color); fg[3] *= opacity;
    const ink = over(fg, base);
    const L1 = lum(ink), L2 = lum(base), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const text = label(e);
    if (ratio < 3 && !seen.has(text)) { seen.add(text); out.contrast.push({text, ratio: round(ratio)}); }
  }
  return out;
}
"""

COLOUR = re.compile(r"\b(?:bg|text|border|ring|outline|fill|stroke|from|via|to|decoration|shadow|divide)-\[(?:#|rgb|hsl|oklch|color)")
TEXT_SIZE = re.compile(r"\btext-\[\d+(?:\.\d+)?(?:px|rem|em)\]")


def scan_source(paths: list[str]) -> list[str]:
    found = []
    for path in paths:
        for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for match in COLOUR.finditer(line):
                found.append(f"{path}:{number}: colour written in the page ({match.group(0)}…) "
                             "→ declare it in Theme(semantic=… / palette=…) and use its name")
            for match in TEXT_SIZE.finditer(line):
                found.append(f"{path}:{number}: text size written in the page ({match.group(0)}) "
                             "→ the component's size=, or Theme(text=…)")
    return found


def findings(mode: str, m: dict) -> list[str]:
    lines = []
    for t in m["tables"]:
        lines.append(f'[{mode}] table "{t['table']}": {', '.join(t['misaligned'])} '
                     "→ a header follows its column's alignment (no text-left forced "
                     "in the theme)")
    for s in m["spill"]:
        lines.append(f'[{mode}] "{s['control']}" sticks out of "{s['panel']}" by {s['over']} px '
                     "→ one size down for the row (size=), or a wider column")
    g = m.get("grammar")
    if g:
        sizes = sorted(g["sizes"].items(), key=lambda kv: -int(kv[0]))
        if len(sizes) > 5:
            listed = ", ".join(f"{size} px ({text[:20]!r})" for size, text in sizes)
            lines.append(f"[{mode}] grammar: {len(sizes)} text sizes in the page ({listed}) "
                         "→ five at most: the title, the section titles, the text, the "
                         "secondary text, a key figure (12 px labels aside)")
        if len(g["solids"]) > 1:
            lines.append(f"[{mode}] grammar: {len(g['solids'])} solid buttons "
                         f"({', '.join(g['solids'][:4])}) → only one, the main action; "
                         "the others in soft, surface or ghost")
        for e in g["edges"]:
            lines.append(f'[{mode}] grammar: "{e['block']}" is {e['off']} px off the page\'s '
                         f"{e['side']} edge → every block on the same two lines")
        if g["section"] is not None and g["inner"] and g["section"] < 1.5 * g["inner"]:
            lines.append(f"[{mode}] grammar: {g['section']} px between the sections, {g['inner']} px "
                         "inside the cards → more air between the sections (gap= of the page's stack)")
    for c in m["contrast"]:
        lines.append(f'[{mode}] unreadable: "{c['text']}" has a contrast of {c['ratio']}:1 on its surface '
                     "→ the text colour comes from the surface (no text-text/text-muted "
                     "forced on a coloured card)")
    return lines


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url")
    parser.add_argument("--size", default="1440x900")
    parser.add_argument("--out", default="shots")
    parser.add_argument("--source", action="append", default=[],
                        help="page file to scan for colours and text sizes (repeatable)")
    args = parser.parse_args()
    width, height = (int(v) for v in args.size.split("x"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    report = scan_source(args.source)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for scheme in ("light", "dark"):
            page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=scheme)
            # An app with a live stream (SSE) never goes network-idle: wait
            # for the load, then for idle a few seconds at most.
            response = page.goto(args.url, wait_until="load")
            with contextlib.suppress(PlaywrightTimeout):  # a live stream keeps it busy
                page.wait_for_load_state("networkidle", timeout=5000)
            if response is None or response.status >= 400:
                print(f"The page answers {response.status if response else 'nothing'}: nothing to measure.")
                return 2
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(1000)
            page.screenshot(path=str(out / f"composition-{scheme}.png"), full_page=True)
            report += findings(scheme, page.evaluate(MEASURE))
            page.close()
        browser.close()

    for line in report:
        print(line)
    print(f"\n{len(report)} finding(s) — screenshots in {out}")
    return 1 if report else 0


if __name__ == "__main__":
    sys.exit(main())
