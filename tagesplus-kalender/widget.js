// Tagesplus-Kalender: der Monat als Kalender, jeder Tag mit seinem Plus oder Minus in Euro (Kachel grün oder rot),
// oben das Plus des Monats und von heute. Daten: data.json aus der Bot-Sitzung (storage "data"): "tage" mit je Tag "tag", "eur", "plus", "minus".
const LIME = "#8BEA4E", CORAL = "#FF8A80", TRACK = "#FFFFFF26", WIN = "#1D3B22", LOSS = "#47201F", PLAIN = "#1C1C1C";
const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o });
  return { ground, well, ink, gray, accent, muted, t, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    root: { containerBackground: { linear: [ground, ground] }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };
const S = system({ ground: "#111111", well: "#262626", ink: "#FFFFFF", gray: "#FFFFFFB3", accent: LIME, muted: "#FFFFFF8C" });
const { t, second, root } = S, WIDE = { maxWidth: "infinity" }, LEFT = { ...WIDE, frameAlign: "leading" };
const muted = (s, font = 13, o = {}) => t(s, font, "regular", { color: S.muted, ...o });

// Dates, from start.js as they are
const DAY = 86400000;
const dayAt = (year, month, day) => Date.UTC(year, month - 1, day) / DAY;
const FORMATS = new Map(), formatOf = (locale, options) => { const key = locale + JSON.stringify(options); if (!FORMATS.has(key)) FORMATS.set(key, new Intl.DateTimeFormat(locale, options)); return FORMATS.get(key); };
const dayOf = (when, zone) => {
  if (typeof when === "string" && /^\d{4}-\d{2}-\d{2}([T ][\d:.]+)?$/.test(when)) return dayAt(+when.slice(0, 4), +when.slice(5, 7), +when.slice(8, 10));
  if (typeof when === "number" && Math.abs(when) < 1e7) return when;
  const date = new Date(typeof when === "number" && when >= 1e9 && when < 4e9 ? when * 1000 : when ?? NaN), p = {};
  if (isNaN(date)) return NaN;
  for (const { type, value } of formatOf("en-US", { timeZone: zone, year: "numeric", month: "numeric", day: "numeric" }).formatToParts(date)) p[type] = +value;
  return dayAt(p.year, p.month, p.day);
};
const partsOf = day => { const d = new Date(day * DAY); return { year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, n: d.getUTCDate(), weekday: d.getUTCDay() }; };
const sayDay = (day, locale, options = { weekday: "short", month: "short", day: "numeric" }) => formatOf(locale, { ...options, timeZone: "UTC" }).format(new Date(day * DAY));
const daysFrom = (first, n) => Array.from({ length: n }, (_, i) => first + i);
const midnights = (now, n = 3) => Array.from({ length: n }, (_, i) => { const d = new Date(now); return { at: new Date(d.getFullYear(), d.getMonth(), d.getDate() + i + 1).getTime() + 1000, state: {} }; });
const weekOf = (day, firstWeekday = 0) => daysFrom(day - (partsOf(day).weekday - firstWeekday + 7) % 7, 7);
const monthGrid = (year, month, firstWeekday = 0) => { const first = weekOf(dayAt(year, month, 1), firstWeekday)[0], weeks = Math.ceil((dayAt(year, month + 1, 1) - first) / 7); return Array.from({ length: weeks }, (_, w) => daysFrom(first + w * 7, 7).map(day => ({ day, n: partsOf(day).n, inMonth: partsOf(day).month === (month + 11) % 12 + 1 }))); };
const weekdayLabels = (locale, firstWeekday = 0, width = "narrow") => daysFrom(3 + firstWeekday, 7).map(day => sayDay(day, locale, { weekday: width }));

// Values
const num = v => (typeof v === "number" && isFinite(v) ? v : null);
const str = (v, n) => (typeof v === "string" ? v.trim().slice(0, n) : "");
const NUMS = new Map(), numberOf = (locale, o) => { const k = locale + JSON.stringify(o); if (!NUMS.has(k)) NUMS.set(k, new Intl.NumberFormat(locale, o)); return NUMS.get(k); };
const eur = (ctx, v) => v == null ? "–" : numberOf(ctx.locale, { style: "currency", currency: "EUR", signDisplay: "exceptZero", minimumFractionDigits: 0, maximumFractionDigits: Math.abs(v) < 10 ? 1 : 0 }).format(v);
// On a tile: no euro sign (the head says €), from 1000 on in thousands
const short = (ctx, v) => Math.abs(v) >= 999.5 ? numberOf(ctx.locale, { signDisplay: "exceptZero", maximumFractionDigits: 1 }).format(v / 1000) + "K" : numberOf(ctx.locale, { signDisplay: "exceptZero", maximumFractionDigits: 0 }).format(v);
const whole = (ctx, v) => numberOf(ctx.locale, { maximumFractionDigits: 0 }).format(v);
const tone = v => (v > 0 ? LIME : v < 0 ? CORAL : S.ink);
const stale = (ctx, d) => !!(d && d.at && ctx.now - d.at >= 3 * 3600000);   // the bot sends at least each hour: 2 missed and 1 hour more
const sum = (list, k) => list.reduce((a, x) => a + (x[k] || 0), 0);
const dayName = (ctx, day) => formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: "UTC" }).format(new Date(day * DAY));

// The month of today: its grid, each day with what it brought, and the sums
const month = ctx => {
  const today = dayOf(ctx.now, ctx.timeZone), p = partsOf(today), d = ctx.state.d;
  const days = d ? d.days.filter(x => { const q = partsOf(x.day); return q.year === p.year && q.month === p.month && x.day <= today; }) : [];
  const by = Object.fromEntries(days.map(x => [x.day, x])), ranked = [...days].sort((a, b) => b.eur - a.eur);
  const fresh = d && d.at && dayOf(d.at, ctx.timeZone) === today;
  return { today, p, d, days, by, total: d ? sum(days, "eur") : null, wins: days.filter(x => x.eur > 0).length, losses: days.filter(x => x.eur < 0).length,
    best: ranked[0] || null, worst: ranked.length > 1 ? ranked[ranked.length - 1] : null, now: by[today] ? by[today].eur : fresh ? 0 : null,
    plus: days.length && days.every(x => x.plus != null && x.minus != null) ? [sum(days, "plus"), sum(days, "minus")] : null,
    grid: monthGrid(p.year, p.month, 1), size: partsOf(dayAt(p.year, p.month + 1, 0)).n,
    name: formatOf(ctx.locale, { month: "long", timeZone: "UTC" }).format(new Date(dayAt(p.year, p.month, 1) * DAY)) };
};
// All of it is paper trading, no real money: each family says "Papier"
const word = m => (m.total < 0 ? "Papier-Minus" : "Papier-Plus");
const label = m => word(m) + " im " + m.name;
const daysText = m => !m.d ? "Wartet auf den Bot" : !m.days.length ? "Noch kein Tag mit Trades" : m.wins + (m.wins === 1 ? " Tag" : " Tage") + " im Plus, " + m.losses + " im Minus";

// Parts
const hero = (ctx, m, size, o = {}) => t(m.d ? eur(ctx, m.total) : "–", size, "bold", { color: m.d ? tone(Math.round(m.total)) : S.gray, privacy: true, accentable: true, contentTransition: "numericText", minScale: 0.75, height: Math.ceil(size * 1.2), ...LEFT, ...o });
const todayText = (ctx, m) => (m.now == null ? "–" : eur(ctx, m.now));
const top = (ctx, m) => HStack({ align: "top", spacing: 8, ...LEFT, height: 52 },
  VStack({ align: "leading", spacing: 0, ...LEFT }, second(label(m), 15, { ...LEFT, height: 18 }), hero(ctx, m, 28)),
  VStack({ align: "trailing", spacing: 0 }, second("Heute", 15, { height: 18 }), t(todayText(ctx, m), 20, "bold", { color: m.now == null ? S.gray : tone(m.now), privacy: true, height: 24, fixedSize: true })));
const age = (ctx, m) => [muted("Stand", 13, { fixedSize: true }), Text({ date: m.d.at, style: "relative", font: 13, color: S.muted, lineLimit: 1, fixedSize: true })];
const foot = (ctx, m) => HStack({ spacing: 4, ...LEFT, height: 16 }, second(daysText(m), 13, LEFT), ...(stale(ctx, m.d) ? age(ctx, m) : []));
const head = ctx => HStack({ spacing: 4, ...WIDE, height: 18 }, weekdayLabels(ctx.locale, 1, "short").map(s => muted(s.replace(/\.$/, ""), 15, { ...WIDE, frameAlign: "center" })));
// A day: its number, and on a green or red tile what it brought. Today has a ring; days to come and days with no trade stay plain
const tile = (ctx, m, c, h) => {
  if (!c.inMonth) return VStack({ ...WIDE, height: h });
  const v = m.by[c.day], now = c.day === m.today;
  return VStack({ spacing: h >= 37 ? 5 : h >= 34 ? 2 : 0, ...WIDE, height: h, cornerRadius: 8, background: v ? (v.eur > 0 ? WIN : v.eur < 0 ? LOSS : S.well) : now ? S.well : PLAIN, ...(now ? { border: { color: LIME, width: 1.5 } } : {}) },
    t(c.n, 13, now ? "semibold" : "regular", { color: now ? S.ink : v ? S.gray : S.muted }),
    v ? t(short(ctx, v.eur), 13, "semibold", { color: tone(Math.round(v.eur)), privacy: true, minScale: 0.75 }) : null);
};
// The weeks stand 8 apart; a month of 6 weeks needs 4 to keep 2 lines on each tile
const grid = (ctx, m, h) => { const rows = m.grid.length, sp = rows > 5 ? 4 : 8, th = Math.floor((h - (rows - 1) * sp) / rows);
  return VStack({ spacing: sp, ...WIDE, height: h }, m.grid.map(week => HStack({ spacing: 4, ...WIDE, height: th }, week.map(c => tile(ctx, m, c, th))))); };
// The month as marks, where no amounts fit: a day in plus full, a day in minus half as strong, so that a tinted Home Screen tells them apart too
const dots = (m, o) => { const cells = m.grid.flat(), at = cells.findIndex(c => c.day === m.today);
  return Dots({ data: cells.map(c => !c.inMonth ? null : m.by[c.day] ? (m.by[c.day].eur > 0 ? LIME : m.by[c.day].eur < 0 ? "#FF8A8080" : "#FFFFFF59") : 0), columns: 7, gap: 0.3, shape: "rounded", empty: TRACK,
    today: at < 0 ? undefined : at, privacy: true, label: "Tage des Monats, grün im Plus, rot im Minus", ...o }); };
// Each day of the month as a bar on 1 base line: up in green, down in red, a dot for a day with no trade
const bars = (m, room, h) => {
  const gap = 3, w = Math.max(3, Math.floor((room - (m.size - 1) * gap) / m.size)), up = Math.max(1, ...m.days.map(x => x.eur)), down = Math.max(0, ...m.days.map(x => -x.eur));
  const hu = Math.min(h, Math.max(w, Math.round(h * up / (up + down)))), hd = h - hu;
  return HStack({ spacing: gap, align: "top", height: h, privacy: true, label: "Balken je Tag, grün im Plus, rot im Minus", ...LEFT }, daysFrom(dayAt(m.p.year, m.p.month, 1), m.size).map(day => { const v = m.by[day];
    return VStack({ spacing: 0, width: w, height: h },
      ZStack({ align: "bottom", width: w, height: hu }, v && v.eur > 0 ? Capsule({ fill: LIME, width: w, height: Math.max(w, v.eur / up * hu) }) : v && v.eur < 0 ? null : Circle({ fill: day === m.today ? LIME : TRACK, width: w, height: w })),
      hd > 0 ? ZStack({ align: "top", width: w, height: hd }, v && v.eur < 0 ? Capsule({ fill: CORAL, width: w, height: Math.max(w, -v.eur / down * hd) }) : null) : null); }));
};
const fact = (head, value, color = S.ink) => HStack({ spacing: 8, ...LEFT, height: 18 }, second(head, 13, { ...LEFT, minScale: 0.85 }), t(value, 13, "semibold", { color, privacy: true, fixedSize: true }));
const facts = (ctx, m) => VStack({ align: "leading", spacing: 2, ...LEFT },
  fact("Bester Tag" + (m.best ? ", " + dayName(ctx, m.best.day) : ""), m.best ? eur(ctx, m.best.eur) : "–", m.best ? tone(Math.round(m.best.eur)) : S.gray),
  fact("Schwächster Tag" + (m.worst ? ", " + dayName(ctx, m.worst.day) : ""), m.worst ? eur(ctx, m.worst.eur) : "–", m.worst ? tone(Math.round(m.worst.eur)) : S.gray),
  fact("Schnitt pro Tag", m.days.length ? eur(ctx, m.total / m.days.length) : "–", m.days.length ? tone(Math.round(m.total)) : S.gray),
  fact("Trades gewonnen : verloren", m.plus ? whole(ctx, m.plus[0]) + " : " + whole(ctx, m.plus[1]) : "–"));

widget = {
  layout: 2,
  initialState: { d: null },
  refreshMinutes: 60,
  timeline(ctx) { return midnights(ctx.now); },   // the ring moves to the new day, and a new month starts, with no load
  async load(ctx) {
    const d = storage.get("data", null);
    if (!d || typeof d !== "object") { ctx.state.d = null; return; }
    const days = (Array.isArray(d.tage) ? d.tage : []).filter(x => x && typeof x === "object" && !isNaN(dayOf(str(x.tag, 10), "UTC")) && num(x.eur) != null)
      .map(x => ({ day: dayOf(str(x.tag, 10), "UTC"), eur: num(x.eur), plus: num(x.plus), minus: num(x.minus) })).slice(-62);
    ctx.state.d = { at: Date.parse(d.at) || null, was: str(d.was, 24), days };
  },
  render(ctx) {
    const f = ctx.family, m = month(ctx), gap = h => VStack({ height: h }), old = stale(ctx, m.d);
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 },
      second(word(m), 13, { ...LEFT, height: 16 }), hero(ctx, m, 28),
      old ? muted("Stand ist veraltet", 13, { ...LEFT, height: 16 }) : t("Heute " + todayText(ctx, m), 13, "semibold", { color: m.now == null ? S.gray : tone(m.now), privacy: true, ...LEFT, height: 16 }),
      gap(6), dots(m, { maxWidth: "infinity", maxHeight: "infinity", frameAlign: "topLeading" }));
    if (f === "medium") return HStack({ ...root, align: "top", spacing: 16 },
      VStack({ align: "leading", spacing: 0, width: 158, maxHeight: "infinity", frameAlign: "topLeading" },
        second(m.name + " · Papier", 15, { ...LEFT, height: 18, minScale: 0.87 }), hero(ctx, m, 28), gap(6),
        HStack({ spacing: 6, ...LEFT, height: 18 }, second("Heute", 15, { fixedSize: true }), t(todayText(ctx, m), 15, "semibold", { color: m.now == null ? S.gray : tone(m.now), privacy: true, ...LEFT })), Spacer({ minLength: 8 }),
        old ? HStack({ spacing: 4, ...LEFT, height: 16 }, age(ctx, m)) : second(m.d ? m.wins + (m.wins === 1 ? " Tag" : " Tage") + " im Plus" : "Wartet auf den Bot", 13, { ...LEFT, height: 16 })),
      dots(m, { maxWidth: "infinity", maxHeight: "infinity", frameAlign: "trailing" }));
    if (f === "extraWide") return HStack({ ...root, align: "top", spacing: 32 },
      VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, top(ctx, m), gap(12), foot(ctx, m), gap(8), facts(ctx, m), gap(12), bars(m, (ctx.width - 72) / 2, ctx.height - 40 - 178)),
      VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, head(ctx), gap(3), grid(ctx, m, ctx.height - 61)));
    const xl = f === "extraLarge";
    return VStack({ ...root, align: "leading", spacing: 0 }, top(ctx, m), gap(6), head(ctx), gap(3), grid(ctx, m, 217), gap(6), foot(ctx, m),
      xl ? gap(16) : null, xl ? facts(ctx, m) : null, xl ? gap(12) : null, xl ? bars(m, ctx.width - 40, ctx.height - 40 - 424) : null);
  },
  lockScreen: {
    circular: ctx => { const m = month(ctx); return VStack({ spacing: 0 }, Text("Heute", { font: 12, lineLimit: 1 }), Text(m.now == null ? "–" : short(ctx, m.now), { font: 17, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: true })); },
    rectangular: ctx => { const m = month(ctx); return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
      Text(m.d ? word(m) + " " + eur(ctx, m.total) : "Tagesplus", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: !!m.d }),
      Text("Heute " + todayText(ctx, m), { font: 15, lineLimit: 1, minScale: 0.6, privacy: true }),
      Text(daysText(m), { font: 15, lineLimit: 1, minScale: 0.6, color: "secondary" })); },
    inline: ctx => { const m = month(ctx); return Text(m.d ? "Heute " + todayText(ctx, m) + " · " + m.name.slice(0, 3) + " " + short(ctx, m.total) : "Tagesplus wartet"); },
  },
  extraWide: ctx => widget.render(ctx),
};
