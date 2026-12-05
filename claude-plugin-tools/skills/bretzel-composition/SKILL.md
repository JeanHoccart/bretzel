---
name: bretzel-composition
description: Use after `bretzel check` and `bretzel probe` on a Bretzel screen whose look matters (a mockup to validate, "make it look good", "like this shot"). Measures in a real browser, light and dark, what the probe does not judge — contrast, table headers, controls sticking out of a panel, colours and text sizes written in the page, the grammar of the page column — and says how to fix each finding.
---

# Measure a screen's composition

`bretzel probe` already judges the bottoms of a row, a stretched panel
left empty, a table against its rows and its toolbar, and the size steps
of each panel. The script of this skill measures the rest, in light and
dark, on the page as served:

```bash
py <skill dir>/scripts/composition.py http://127.0.0.1:<port>/ --source mockups/<screen>.py --out mockups/shots/<screen>
```

`<skill dir>` is this skill's base directory. It needs Playwright
(`pip install "bretzel[probe]"`), opens only the address it is given, and
writes the two screenshots in `--out`.

It reports:

1. **table** — a header on the wrong side of its column's values;
2. **spill** — a control sticking out of the panel that holds it;
3. **grammar** — in the page column: five text sizes at most (12 px
   labels aside), one solid button, every block on the same two edges,
   more air between sections than inside panels;
4. **contrast** — a text that does not read on the surface under it
   (3:1 at least), in either mode;
5. **source** — a colour or a text size written in the page code instead
   of the theme.

Each finding says how to fix it. Fix them all, then run it again until it
prints 0. The grammar is a tool to find defects, not a reason to flatten
a look the user already likes: when a strong choice is deliberate (big
titles, a bold accent), keep it and say so.
