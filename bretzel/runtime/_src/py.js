/* py.js — Python's meaning, evaluated in the browser.
 *
 * The client algebra (``bretzel/state/scopes/client.py``) turns
 * ``state.subject.strip()`` into ``$bz.py.strip(…)`` in a directive. Each
 * function here gives the answer Python gives on the same value, not
 * JavaScript's: ``x[-1]`` is the last item, ``-7 % 3`` is 2, ``round(2.5)``
 * is 2, a length counts characters (code points, not UTF-16 units), a list
 * holds an item that is EQUAL to it, not the same object, an empty list is
 * false and two equal lists are ``==``.
 *
 * One departure, on purpose: an absent value (``null`` / ``undefined``)
 * never throws — the browser has nowhere to raise Python's error. As a
 * text it reads ``""``, as a list ``[]``; an index or a key that is not
 * there gives ``null``.
 *
 * The twin is held by
 * ``tests/runtime_js/test_the_client_algebra_answers_like_python.py``: every
 * method of the algebra, evaluated in Python and here over one table of
 * cases; a method without a case turns it red.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});
  const own = Object.prototype.hasOwnProperty;

  // Python's ``str.isspace()`` set. JS's ``\s`` differs: it has U+FEFF and
  // lacks U+001C–U+001F and U+0085.
  const SPACE = "[\\t\\n\\x0b\\x0c\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]";
  const EDGES = new RegExp("^" + SPACE + "+|" + SPACE + "+$", "g");
  const SURROGATE = new RegExp("[\\ud800-\\udfff]");

  function text(v) {
    return v == null ? "" : String(v);
  }

  // A text as Python indexes it: one entry per code point. Without a
  // surrogate, the UTF-16 units already are the code points.
  function units(v) {
    if (Array.isArray(v)) return v;
    const s = text(v);
    return SURROGATE.test(s) ? Array.from(s) : s;
  }

  // Python's ``==`` on JSON values: by value, lists and dicts included.
  function eq(a, b) {
    if (a === b) return true;
    if (a == null || b == null || typeof a !== "object" || typeof b !== "object") {
      return a == null && b == null;
    }
    if (Array.isArray(a) !== Array.isArray(b)) return false;
    const ka = Object.keys(a);
    const kb = Object.keys(b);
    return ka.length === kb.length &&
      ka.every(function (k) { return own.call(b, k) && eq(a[k], b[k]); });
  }

  // Python's ``bool(v)`` on JSON values: an empty list or dict is false,
  // as are ``0``, ``""`` and ``None`` (JS: ``[]`` and ``{}`` are true).
  function truth(v) {
    if (v == null) return false;
    if (typeof v === "object") return (Array.isArray(v) ? v : Object.keys(v)).length > 0;
    return typeof v === "number" ? v !== 0 : !!v;
  }

  function indexOf(list, x) {
    for (let i = 0; i < list.length; i++) if (eq(list[i], x)) return i;
    return -1;
  }

  // ``x % y`` takes the DIVISOR's sign in Python, the dividend's in JS.
  function mod(a, b) {
    const m = a % b;
    return m && (m < 0) !== (b < 0) ? m + b : m;
  }

  // The decimals of ``x`` rounded to ``f`` places as Python does: on the
  // number's exact binary value (``2.675`` → ``2.67``), a true tie to the
  // even digit (``0.125`` → ``0.12``). ``toFixed`` has the first and
  // breaks ties away from zero; ``Intl`` rounds the SHORTEST decimal
  // (``2.675`` → ``2.68``), so neither alone is Python.
  function fixed(x, f) {
    const s = x.toFixed(f);
    if (!isFinite(x) || Math.abs(x) >= 1e21) return s;
    const exact = Math.abs(x).toFixed(Math.min(100, f + 30));
    const dot = exact.indexOf(".");
    const kept = exact.slice(0, f ? dot + 1 + f : dot);
    if (!/^50*$/.test(exact.slice(dot + 1 + f))) return s;
    if (+kept[kept.length - 1] % 2) return s;
    return (x < 0 ? "-" : "") + kept;
  }

  function round(x, n) {
    if (x == null || x === "" || isNaN(x)) return x;
    return Number(fixed(Number(x), n || 0));
  }

  const formats = {};
  function numberFormat(tag, digits, group, plus) {
    const key = tag + "|" + digits + "|" + group + "|" + plus;
    if (!formats[key]) {
      const options = {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
        useGrouping: group,
        signDisplay: plus ? "always" : "auto",
      };
      try {
        formats[key] = new Intl.NumberFormat(tag, options);
      } catch (e) {
        formats[key] = new Intl.NumberFormat("en", options);
      }
    }
    return formats[key];
  }

  // The language's percent pattern around an already written number:
  // « 12,5 % » in French, « 12.5% » in English, « %12,5 » in Turkish.
  // Read once per language: ``[before, after]`` the number.
  const NUMBER_PARTS = ["integer", "group", "decimal", "fraction", "minusSign", "plusSign"];
  const percents = {};
  function percent(tag, number) {
    if (!percents[tag]) {
      const around = ["", ""];
      try {
        let side = 0;
        new Intl.NumberFormat(tag, { style: "percent" }).formatToParts(1).forEach(function (p) {
          if (NUMBER_PARTS.indexOf(p.type) >= 0) side = 1;
          else around[side] += p.value;
        });
      } catch (e) {
        around[1] = "%";
      }
      percents[tag] = around;
    }
    return percents[tag][0] + number + percents[tag][1];
  }

  // ``format(x, spec)``, the spec parsed on the server into its type
  // (``f`` / ``d`` / ``%``), decimals, grouping and sign. The digits are
  // Python's (``fixed``); the separators are the page's language's.
  function format(v, type, digits, group, plus) {
    if (v == null || v === "") return "";
    const n = Number(v);
    if (isNaN(n)) return "";
    if (!isFinite(n)) return n > 0 ? "inf" : "-inf";
    const tag = $bz.locale ? $bz.locale.tag() : "en";
    const plain = fixed(type === "%" ? n * 100 : n, digits);
    const out = numberFormat(tag, digits, group, plus).format(plain);
    return type === "%" ? percent(tag, out) : out;
  }

  // The list writes: a NEW list each time, so the signal sees a change.
  function removed(list, x) {
    const l = list || [];
    const i = indexOf(l, x);
    return i < 0 ? l : l.slice(0, i).concat(l.slice(i + 1));
  }

  $bz.py = {
    eq: eq,
    truth: truth,
    // ``x and y`` / ``x or y``: one of the operands, chosen on Python's
    // truth of the first.
    and_: function (a, b) { return truth(a) ? b : a; },
    or_: function (a, b) { return truth(a) ? a : b; },
    mod: mod,
    round: round,
    len: function (v) {
      if (v == null) return 0;
      if (Array.isArray(v) || typeof v === "string") return units(v).length;
      if (typeof v === "object") return Object.keys(v).length;
      return 0;
    },
    contains: function (v, x) {
      if (v == null) return false;
      if (Array.isArray(v)) return indexOf(v, x) >= 0;
      if (typeof v === "object") return typeof x === "string" && own.call(v, x);
      return text(v).includes(text(x));
    },
    strip: function (v) { return text(v).replace(EDGES, ""); },
    lower: function (v) { return text(v).toLowerCase(); },
    upper: function (v) { return text(v).toUpperCase(); },
    startswith: function (v, s) { return text(v).startsWith(text(s)); },
    endswith: function (v, s) { return text(v).endsWith(text(s)); },
    // Every occurrence; an empty ``a`` matches between every character,
    // as in Python (``"ab".replace("", "-")`` is ``"-a-b-"``).
    replace: function (v, a, b) {
      const s = text(v), old = text(a), by = text(b);
      if (old) return s.split(old).join(by);
      return s ? by + Array.from(s).join(by) + by : by;
    },
    item: function (v, k) {
      if (v == null) return null;
      if (typeof k === "number") {
        if (!Number.isInteger(k) || !(Array.isArray(v) || typeof v === "string")) return null;
        const s = units(v);
        const i = k < 0 ? s.length + k : k;
        return i >= 0 && i < s.length ? s[i] : null;
      }
      if (typeof v === "object" && !Array.isArray(v) && typeof k === "string" && own.call(v, k)) {
        return v[k];
      }
      return null;
    },
    slice: function (v, a, b) {
      const s = units(v);
      const out = s.slice(a == null ? 0 : a, b == null ? s.length : b);
      return Array.isArray(out) && !Array.isArray(v) ? out.join("") : out;
    },
    lookup: function (v, pairs, fallback) {
      const key = v === undefined ? null : v;
      for (let i = 0; i < pairs.length; i++) if (eq(pairs[i][0], key)) return pairs[i][1];
      return fallback;
    },
    format: format,
    removed: removed,
    toggled: function (list, x) {
      return indexOf(list || [], x) < 0 ? (list || []).concat([x]) : removed(list, x);
    },
  };
})();
