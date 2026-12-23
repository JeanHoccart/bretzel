/* locale.js — month and weekday names, derived from the language.
 *
 * ⚠️ **This slab's place in ``runtime/sources.py`` is an ORDERING
 * CONSTRAINT.** It must load before ``calendar.js``, which calls
 * ``customElements.define('bz-calendar', …)``: that IMMEDIATELY upgrades
 * every calendar already in the DOM, and their constructor then reads
 * ``$bz.locale.weekdayNames()``.
 *
 * Loaded later, it costs **one exception thrown per calendar**. The
 * screen recovers — the ``bz-text`` directive comes back later — but the
 * flood of errors stops ``networkidle`` arriving, and a suite waiting
 * for it hangs.
 *
 * This file depends on nothing (it creates ``window.$bz`` if needed), so
 * it could live anywhere before that consumer. It is placed JUST before
 * it so that a reader wondering "why here?" finds the answer on the
 * list's next line.
 *
 * Guarded by ``tests/runtime_js/test_no_page_throws_on_load.py``, which
 * loads the component pages and requires ZERO exception. A STATIC
 * gate (forbidding a read of a ``$bz.<ns>`` set later) would flag
 * legitimate cases: DEFERRED reads, in functions called well after load.
 * What sets the defect apart is the MOMENT of the read, and only a
 * browser separates them.
 *
 * Exposed as window.$bz.locale, read by calendar.js and by the bz-*
 * expressions (``bz-text="$bz.locale.monthName(month)"``).
 *
 * Why here rather than on the server side
 * ----------------------------------------
 * Python has no safe way of naming a month in a given language: the
 * stdlib's ``locale`` module is process-GLOBAL state (and depends on the
 * locales installed on the machine), and Babel would be a dependency —
 * which the charter excludes. The browser, for its part, already ships
 * the complete table: ``Intl.DateTimeFormat`` gives it for any BCP-47
 * tag, without one extra byte.
 *
 * The language comes from ``<html lang>``, which ``Bretzel(lang=...)``
 * sets — not from an ad hoc attribute. It is the standard place, the one
 * a screen reader already reads to choose its voice, and the only one
 * that stays right if the app changes it by hand.
 *
 *   $bz.locale.tag()            the current tag ("fr", "en"…)
 *   $bz.locale.monthNames()     12 long names, January first
 *   $bz.locale.monthName(i)     a single one, 0-indexed
 *   $bz.locale.weekdayNames()     7 NARROW names ("M", "T"…), SUNDAY first
 *   $bz.locale.weekdayLongNames() the same in full, for a ``title=``
 *   $bz.locale.weekdayShortNames() the language's own abbreviation
 *                                ("Mon", "lun.", "Mo."), for a column wide
 *                                enough — never a full name cut short
 *
 * ⚠️ NARROW, not short: the calendar's column is written in density
 * steps and its text in text steps, and only the first follows
 * ``--spacing``. "Wed" / "mer." overflow their column, even at the
 * DEFAULT density. One letter fits any step; the full name rides the
 * column's ``title=``.
 *
 * ⚠️ Sunday first, always: it is ``Date.getDay()``'s order, and it is
 * the component that rotates the list according to ``weekstart``. A list
 * written Monday-first — the French reflex — shifts every column by a
 * day.
 */
(function () {
  "use strict";
  const $bz = (window.$bz = window.$bz || {});

  // A fallback if the engine has no usable Intl, or if the tag is
  // invalid (Intl RAISES on "français"). It is exactly what the
  // framework returned before, so a fallback changes nothing for
  // anybody.
  const FALLBACK_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ];
  const FALLBACK_WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const FALLBACK_NARROW = FALLBACK_WEEKDAYS.map(function (d) { return d[0]; });

  // ``2023-01-01`` IS a Sunday, and 2023 has twelve months — the two
  // anchors we need. Everything is computed in UTC: building these dates
  // in local time would shift by a day west of Greenwich, so the day's
  // name too.
  const SUNDAY = Date.UTC(2023, 0, 1);
  const DAY_MS = 86400000;

  const memo = Object.create(null);

  function names(tag) {
    let entry = memo[tag];
    if (entry) return entry;
    try {
      const month = new Intl.DateTimeFormat(tag, {
        month: "long",
        timeZone: "UTC",
      });
      const weekday = new Intl.DateTimeFormat(tag, {
        weekday: "narrow",
        timeZone: "UTC",
      });
      // The FULL name, for the column headers' ``title=``. Same memo,
      // same construction: seven more calls, once per language tag,
      // never per calendar.
      const weekdayLong = new Intl.DateTimeFormat(tag, {
        weekday: "long",
        timeZone: "UTC",
      });
      const weekdayShort = new Intl.DateTimeFormat(tag, {
        weekday: "short",
        timeZone: "UTC",
      });
      entry = {
        months: FALLBACK_MONTHS.map(function (_, i) {
          return month.format(new Date(Date.UTC(2023, i, 15)));
        }),
        weekdays: FALLBACK_WEEKDAYS.map(function (_, i) {
          return weekday.format(new Date(SUNDAY + i * DAY_MS));
        }),
        weekdaysLong: FALLBACK_WEEKDAYS.map(function (_, i) {
          return weekdayLong.format(new Date(SUNDAY + i * DAY_MS));
        }),
        weekdaysShort: FALLBACK_WEEKDAYS.map(function (_, i) {
          return weekdayShort.format(new Date(SUNDAY + i * DAY_MS));
        }),
      };
    } catch (e) {
      // The fallback has no full names: the abbreviation is the
      // longest thing it knows, so it is what the ``title`` carries.
      entry = {
        months: FALLBACK_MONTHS,
        weekdays: FALLBACK_NARROW,
        weekdaysLong: FALLBACK_WEEKDAYS,
        weekdaysShort: FALLBACK_WEEKDAYS,
      };
    }
    memo[tag] = entry;
    return entry;
  }

  $bz.locale = {
    tag: function () {
      return (document.documentElement.getAttribute("lang") || "en").trim() || "en";
    },
    monthNames: function () {
      return names(this.tag()).months;
    },
    monthName: function (index) {
      return this.monthNames()[index] || "";
    },
    weekdayNames: function () {
      return names(this.tag()).weekdays;
    },
    weekdayShortNames: function () {
      return names(this.tag()).weekdaysShort;
    },
    weekdayLongNames: function () {
      return names(this.tag()).weekdaysLong;
    },
    digits: plainDigits,
  };

  /* ── $bz.dates — THE date arithmetic and the ONE reader of a typed date ──
   *
   * One place, because copies drift. ``new Date("2026-08-01")`` is UTC
   * midnight — west of Greenwich, July 31 — so a month computed from it
   * can land a month off. Every date here is LOCAL and every string ISO.
   */
  function iso(d) {
    return d.getFullYear() + "-" +
      String(d.getMonth() + 1).padStart(2, "0") + "-" +
      String(d.getDate()).padStart(2, "0");
  }

  /* An ISO day as a LOCAL Date (never `new Date(isoStr)`, which is UTC),
   * or null when it is not one. */
  function fromIso(isoStr) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(isoStr || ""));
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }

  function addDays(isoStr, n) {
    const p = isoStr.split("-");
    return iso(new Date(+p[0], +p[1] - 1, +p[2] + n));
  }

  /* The first day of the month `n` months after the one of `isoStr`. */
  function addMonths(isoStr, n) {
    const d = fromIso(isoStr) || new Date();
    return iso(new Date(d.getFullYear(), d.getMonth() + n, 1));
  }

  /* The first day of the week that CONTAINS `isoStr`, according to
   * `weekstart` (0 = Sunday, 1 = Monday…). The modulo is doubled
   * (`% 7 + 7) % 7`) because JS returns a NEGATIVE remainder for a
   * negative dividend — without it, any day before `weekstart` in its
   * week would go back one week. */
  function weekStartOf(isoStr, weekstart) {
    const p = isoStr.split("-");
    const d = new Date(+p[0], +p[1] - 1, +p[2]);
    const back = (d.getDay() - weekstart + 7) % 7;
    return iso(new Date(+p[0], +p[1] - 1, +p[2] - back));
  }

  /* What the person TYPED, as an ISO day — or `""` when it is empty or
   * names no day (the field then clears). A clean ISO day passes. Digits
   * (`02/07/2027`, `2.7.27`, `05. 08. 2027`) are read back in the form the
   * field SHOWS: the order, the separators, the digits and the calendar of
   * the page's own `Intl` format — no table of locales, and never
   * `new Date(text)`, which reads month first whatever the language and
   * puts a date without a year in 2001. Else a named month (`byName`). A
   * date without its year is this year's, as in a spreadsheet; a day that
   * does not exist (`31/02/2027`) is refused, not rolled over. */
  function typed(text) {
    const s = plainDigits(String(text || "").trim());
    if (!s) return "";
    const clean = /^(\d{4}-\d{2}-\d{2})(?:T.*)?$/.exec(s);
    if (clean) {
      const day = fromIso(clean[1]);
      return day && iso(day) === clean[1] ? clean[1] : "";
    }
    const parts = format(NUMERIC).formatToParts(new Date(2000, 10, 22));
    // What the language writes beside the numbers (« г. », a direction mark).
    let bare = s.replace(/[\u200e\u200f\u061c]/g, "");
    // The longest first: « г. » holds the « . » that parts the numbers.
    parts.filter(function (p) { return p.type === "literal" || p.type === "era"; })
      .map(function (p) { return p.value.replace(/[\u200e\u200f\u061c]/g, "").trim(); })
      .filter(Boolean).sort(function (a, b) { return b.length - a.length; })
      .forEach(function (word) { bare = bare.split(word).join("/"); });
    if (/^[\d\s\/.,\-]+$/.test(bare)) {
      const n = bare.match(/\d+/g) || [];
      if (n.length < 2 || n.length > 3) return "";
      const order = parts.map(function (p) { return p.type; })
        .filter(function (t) { return t === "day" || t === "month" || t === "year"; });
      const dayMonth = order.filter(function (t) { return t !== "year"; });
      const read = n.length === 2 ? dayMonth
        : n[0].length > 2 ? ["year", "month", "day"]
          : n[2].length > 2 ? dayMonth.concat("year") : order;
      const got = {};
      read.forEach(function (t, i) { got[t] = +n[i]; });
      if (got.year === undefined) got.year = shownYear(new Date());
      else if (got.year < 100) got.year += Math.floor(shownYear(new Date()) / 100) * 100;
      const date = fromShown(got.year, got.month, got.day);
      return date ? iso(date) : "";
    }
    const named = byName(s);
    return named && named.day ? iso(named.date) : "";
  }

  /* The digits of the page's language as 0-9 (Arabic, Persian, Bengali). */
  const digits = {};
  function ownDigits() {
    const tag = document.documentElement.lang || "";
    if (!(tag in digits)) {
      let own = [];
      try {
        own = Array.from(new Intl.NumberFormat(tag || undefined, { useGrouping: false })
          .format(9876543210)).reverse();
      } catch (e) { /* an unknown language keeps 0-9 */ }
      digits[tag] = own.length === 10 && own[1] !== "1" ? own : null;
    }
    return digits[tag];
  }
  function plainDigits(text) {
    const own = ownDigits();
    if (!own) return text;
    return Array.from(text).map(function (c) {
      const i = own.indexOf(c);
      return i < 0 ? c : String(i);
    }).join("");
  }
  /* Whether the language counts its years as an ISO date does: Thai writes
   * the Buddhist one (2570), Persian has its own months too. */
  function gregorian() {
    return plainDigits(format({ year: "numeric" }).format(new Date(2000, 5, 15))).includes("2000");
  }
  function shownParts(date) {
    const got = {};
    format({ day: "numeric", month: "numeric", year: "numeric" }).formatToParts(date)
      .forEach(function (p) { got[p.type] = parseInt(plainDigits(p.value), 10); });
    return got;
  }
  function shownYear(date) {
    return gregorian() ? date.getFullYear() : shownParts(date).year || date.getFullYear();
  }
  /* The day shown as (year, month, day), or null when there is none.
   * `Intl` only writes: in another calendar the day is looked for among
   * those of the year around it. */
  function fromShown(y, mo, d) {
    if (gregorian()) {
      const c = new Date(y, mo - 1, d);
      c.setFullYear(y, mo - 1, d);  // a year under 100 stays itself
      return c.getFullYear() === y && c.getMonth() === mo - 1 && c.getDate() === d ? c : null;
    }
    const now = new Date();
    const near = new Date(now.getFullYear() + y - shownYear(now), 6, 1);
    near.setFullYear(near.getFullYear() + y - shownYear(near));
    for (let n = 0; n <= 800; n++) {
      const c = new Date(near.getFullYear(), near.getMonth(), near.getDate() + (n % 2 ? 1 : -1) * (n >> 1));
      const p = shownParts(c);
      if (p.year === y && p.month === mo && p.day === d) return c;
    }
    return null;
  }

  /* The ONE form a search compares, twin of Python's ``fold``
   * (``bretzel/core/text.py``) — the two must give the same string: the
   * server bakes folded options, the browser folds what is typed. The
   * twin is held by ``tests/runtime_js/test_one_fold_on_both_sides.py``. */
  function fold(text) {
    return String(text == null ? "" : text).toLowerCase().normalize("NFKD")
      .replace(/\p{M}/gu, "").toLowerCase()
      .replace(/ß/g, "ss").replace(/ς/g, "σ");
  }
  $bz.fold = fold;

  const monthWords = {};
  function plain(word) {
    return fold(word).replace(/\./g, "");
  }
  /* Every way the page's language names a month: short and long, alone and
   * beside a day (« srpen », « 5. srpna »), then the English names, which
   * people type in any language. */
  function months() {
    const tag = document.documentElement.lang || "";
    if (!monthWords[tag]) {
      const found = {};
      [tag || undefined, "en"].forEach(function (language) {
        ["short", "long"].forEach(function (width) {
          [{ month: width }, { month: width, day: "numeric" },
            { month: width, year: "numeric" }].forEach(function (options) {
            const f = new Intl.DateTimeFormat(language, options);
            for (let m = 0; m < 12; m++) {
              const date = new Date(2000, m, 15);
              const name = f.formatToParts(date).find(function (p) { return p.type === "month"; });
              const number = language === "en" ? m + 1 : shownParts(date).month;
              const word = name ? plain(name.value) : "";
              if (word && !(word in found)) found[word] = number;
            }
          });
        });
      });
      monthWords[tag] = found;
    }
    return monthWords[tag];
  }
  /* A month named in the page's language — « 4 nov. 2026 », « novembre
   * 2026 », « Nov 4, 2026 », « mer. 4 nov. » —: the words are compared,
   * accents and dots aside, to the names of `months`; a weekday name
   * matches none (« mar. » is Tuesday, « mars » March). `null` when no word
   * names a month; `{date, day}` else, `day` false when no day was
   * written or when the month does not hold it. */
  function byName(text) {
    const words = months();
    let month = 0, year = 0, day = 0;
    String(text).split(/[\s,\u2013\u2014\-]+/).forEach(function (token) {
      if (!token) return;
      if (/^\d{4}\.?$/.test(token)) { year = parseInt(token, 10); return; }
      const n = /^(\d{1,2})(?:er|st|nd|rd|th|\.)?$/i.exec(token);
      if (n) { if (!day) day = +n[1]; return; }
      const word = plain(token);
      if (!month && Object.prototype.hasOwnProperty.call(words, word)) month = words[word];
    });
    if (!month) return null;
    year = year || shownYear(new Date());
    const date = day ? fromShown(year, month, day) : null;
    return { date: date || fromShown(year, month, 1), day: !!date };
  }

  /* The month of the value whose FIRST day falls in the month shown, which
   * begins on `date`: what `shownMonth` writes. The same month in the
   * Gregorian calendar; in the Persian one, the next. */
  function monthHeld(date) {
    if (!date) return "";
    return iso(date.getDate() === 1 ? date
      : new Date(date.getFullYear(), date.getMonth() + 1, 1)).slice(0, 7);
  }

  /* A typed month, as ``YYYY-MM`` — or `""`. Digits (`2026-08`,
   * `08/2026`), or the month's name (« novembre 2026 »). */
  function typedMonth(text) {
    let s = plainDigits(String(text || "").trim());
    if (!s) return "";
    // What the language writes around the numbers (« tháng 8 năm 2027 »).
    // Both must be left: elsewhere the word taken out is this month's name.
    if (/^\D+\d/.test(s)) {
      const words = plainDigits(shownMonth(iso(new Date()).slice(0, 7))).split(/[\d\s]+/);
      const bare = words.reduce(function (left, w) { return w ? left.split(w).join(" ") : left; }, s);
      if (/^\s*\d+\s+\d+\s*$/.test(bare)) s = bare.trim();
    }
    const m = s.match(/^(\d{1,4})[^\d]+(\d{1,4})[^\d]*$/);
    if (m) {
      const y = m[1].length === 4 ? +m[1] : +m[2];
      const mo = m[1].length === 4 ? +m[2] : +m[1];
      if (mo < 1 || mo > 12 || y < 1) return "";
      // ``2026-08`` is the value itself, in any calendar.
      return /^\d{4}-\d{2}$/.test(s) ? s : monthHeld(fromShown(y, mo, 1));
    }
    const named = byName(s);
    if (!named) return "";
    return named.day ? iso(named.date).slice(0, 7) : monthHeld(named.date);
  }

  /* What a field SHOWS of its value, in the page's language — the value
   * itself stays ISO, it is what is posted. A day is shown in the
   * language's short NUMERIC form — « 16/10/2026 », « 10/16/2026 » in
   * American English —, the one people write, so what is shown is what
   * one types. A value that is not one (half typed) is shown as it is. */
  const formats = {};
  const NUMERIC = { day: "2-digit", month: "2-digit", year: "numeric" };
  function format(options) {
    const tag = document.documentElement.lang || "";
    const key = tag + JSON.stringify(options);
    if (!formats[key]) formats[key] = new Intl.DateTimeFormat(tag || undefined, options);
    return formats[key];
  }
  function shown(isoStr) {
    const d = fromIso(isoStr);
    return d ? format(NUMERIC).format(d) : String(isoStr || "");
  }
  /* A chart's date tick, in the page's language: « 14h30 » / « 2:30 PM »
   * (`time`), « 02 févr. » / « Feb 02 » (`day`), « févr. 2026 » (`month`),
   * « 2026 » (`year`). The server wrote it with `strftime`, in English. */
  const AXIS = {
    day: { day: "2-digit", month: "short" },
    month: { month: "short", year: "numeric" },
    year: { year: "numeric" },
  };
  function axis(stamp, style) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/.exec(String(stamp || ""));
    if (!m) return String(stamp || "");
    if (style === "time") return shownTime((m[4] || "00") + ":" + (m[5] || "00"));
    const d = new Date(+m[1], +m[2] - 1, +m[3], +(m[4] || 0), +(m[5] || 0));
    return format(AXIS[style] || AXIS.day).format(d);
  }
  /* A day in words, « mardi 3 novembre 2026 » — what a screen reader
   * says of an event's day (the scheduler's cards). */
  function shownLong(isoStr) {
    const d = fromIso(isoStr);
    return d ? format({ weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(d)
      : String(isoStr || "");
  }
  function shownMonth(ym) {
    const m = /^(\d{4})-(\d{2})$/.exec(String(ym || ""));
    return m ? format({ month: "long", year: "numeric" }).format(new Date(+m[1], +m[2] - 1, 1))
      : String(ym || "");
  }
  /* A week by its seven days, from the first one (`weekstart`: 0 =
   * Sunday, 1 = Monday…), whatever day of it the value names: « 02/11/2026
   * – 08/11/2026 ». */
  function shownWeek(isoStr, weekstart) {
    if (!fromIso(isoStr)) return String(isoStr || "");
    const d = fromIso(weekStartOf(isoStr, weekstart || 0));
    const end = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 6);
    const f = format(NUMERIC);
    return f.formatRange ? f.formatRange(d, end) : f.format(d) + " – " + f.format(end);
  }

  /* What a field ASKS for when it is empty: the numeric form one types,
   * in the page's order and separators — « JJ/MM/AAAA » in French,
   * « MM/DD/YYYY » in American English, « DD.MM.YYYY » in German —, as the
   * browser's own date field does. The order comes from the formatter
   * `shown` uses, so the hint, what is shown and what `typed` reads agree;
   * the letters are the framework's texts (`date.typed_day`…), baked by
   * the server. */
  function letters(options, map) {
    return format(options).formatToParts(new Date(2000, 10, 22))
      .map(function (p) { return p.type in map ? map[p.type] : p.value; }).join("");
  }
  function pattern(day, month, year) {
    return letters(NUMERIC, { day: day, month: month, year: year });
  }
  function patternMonth(month, year) {
    return letters({ month: "2-digit", year: "numeric" }, { month: month, year: year });
  }

  /* ── $bz.times — THE clock: an "HH:MM" as the page's language writes it ──
   * One rule for every hour the framework shows (the time picker's field,
   * the scheduler's axis, the hour beside a dragged card): « 14h30 »,
   * « 8h » in French — the form a French reader writes, which `Intl` does
   * not give (« 14:30 ») —, otherwise `Intl`'s, « 2:30 PM » in American
   * English, « 14:30 » in British. The value stays "HH:MM". */
  function french() {
    return (document.documentElement.lang || "").split("-")[0].toLowerCase() === "fr";
  }
  const CLOCK = { hour: "numeric", minute: "2-digit" };
  /* `compact`: a whole hour without its minutes, « 9 AM » — the
   * scheduler's axis, where « 9:00 AM » broke on two lines. French is
   * already compact (« 9h »). */
  function shownTime(hhmm, compact) {
    const m = /^(\d{2}):(\d{2})$/.exec(String(hhmm || ""));
    if (!m) return String(hhmm || "");
    const h = +m[1], mi = +m[2];
    if (french()) return h + "h" + (mi ? m[2] : "");
    const when = new Date(2000, 0, 1, h, mi);
    if (compact && !mi) return format({ hour: "numeric" }).format(when);
    return format(CLOCK).format(when);
  }
  /* What is typed, as "HH:MM" — or "". « 14h30 », « 14:30 », « 14.30 »,
   * « 1430 », « 9 », and a half day in English or in the page's language
   * (« 2:30 PM », « 2 pm », « 2.30p.m. »). */
  function periods() {
    const parts = format(CLOCK).formatToParts(new Date(2000, 0, 1, 15, 0));
    const pm = parts.find(function (p) { return p.type === "dayPeriod"; });
    const am = format(CLOCK).formatToParts(new Date(2000, 0, 1, 3, 0))
      .find(function (p) { return p.type === "dayPeriod"; });
    return { am: am ? foldPeriod(am.value) : "", pm: pm ? foldPeriod(pm.value) : "" };
  }
  function foldPeriod(text) { return String(text).toLowerCase().replace(/[\s.]/g, ""); }
  function typedTime(text) {
    let s = foldPeriod(text);
    if (!s) return "";
    let half = null;
    const local = periods();
    const tail = /(am|pm|a|p)$/.exec(s);
    if (local.pm && s.endsWith(local.pm)) { half = "pm"; s = s.slice(0, -local.pm.length); }
    else if (local.am && s.endsWith(local.am)) { half = "am"; s = s.slice(0, -local.am.length); }
    else if (tail) { half = tail[1][0] === "p" ? "pm" : "am"; s = s.slice(0, -tail[1].length); }
    const m = s.match(/^(\d{1,2})(?:[^\d]?(\d{2}))?[^\d]?$/);
    if (!m) return "";
    let h = +m[1];
    const mi = +(m[2] || 0);
    if (half) {
      if (h < 1 || h > 12) return "";
      h = (h % 12) + (half === "pm" ? 12 : 0);
    }
    if (h > 23 || mi > 59) return "";
    return String(h).padStart(2, "0") + ":" + String(mi).padStart(2, "0");
  }
  /* The empty field's hint, as the browser's own time field writes it:
   * « --h-- » in French, « --:-- -- » in American English. */
  function patternTime() {
    if (french()) return "--h--";
    return format(CLOCK).formatToParts(new Date(2000, 0, 1, 15, 30))
      .map(function (p) { return p.type === "literal" ? p.value : "--"; }).join("");
  }
  /* Does the page's language count its hours by twelve? Never French
   * (the clock above); otherwise `Intl`'s hour cycle — American English
   * yes, British no. The time picker's panel follows it. */
  function twelve() {
    if (french()) return false;
    const cycle = format(CLOCK).resolvedOptions().hourCycle;
    return cycle === "h11" || cycle === "h12";
  }
  /* The two half days as the language names them, « AM » / « PM ». */
  function halves() {
    return [3, 15].map(function (h) {
      const p = format(CLOCK).formatToParts(new Date(2000, 0, 1, h, 0))
        .find(function (x) { return x.type === "dayPeriod"; });
      return p ? p.value : (h < 12 ? "AM" : "PM");
    });
  }
  $bz.times = { shown: shownTime, typed: typedTime, pattern: patternTime,
                twelve: twelve, halves: halves };

  $bz.dates = {
    iso: iso,
    fromIso: fromIso,
    addDays: addDays,
    addMonths: addMonths,
    weekStartOf: weekStartOf,
    typed: typed,
    typedMonth: typedMonth,
    shown: shown,
    shownMonth: shownMonth,
    shownWeek: shownWeek,
    shownLong: shownLong,
    axis: axis,
    pattern: pattern,
    patternMonth: patternMonth,
    /* A typed date, as the first day of its week — the week picker. The
     * field shows the week as a range (« 02/11/2026 – 08/11/2026 »): its
     * first day is what is read. */
    typedWeek: function (text, weekstart) {
      const day = typed(String(text || "").split(/\s[\u2013\u2014-]\s/)[0]);
      return day ? weekStartOf(day, weekstart) : "";
    },
  };
})();
