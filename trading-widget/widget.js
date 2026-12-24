// Trading-Bot im Stil dunkler Finanz-Karten: oben Gesamtplus und Tagesplus aller Strategien zusammen, darunter drei Strategien gleich gezeigt
// (Gesamtergebnis mit Trendpfeil und was seit dem letzten Stand dazukam), Meldung, die Zeile der neuen Papier-Varianten, Balken und die letzten Trades mit Coin-Namen.
// Daten: data.json aus der Bot-Sitzung (storage "data"); die Summen stehen unter "alle", die Strategien oben, unter "zweite" und "dritte", die neuen Varianten als fertiger Text unter "neu".
const LIME = "#8BEA4E", CORAL = "#FF8A80", TRACK = "#FFFFFF26";
const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o });
  return { ground, well, ink, gray, accent, muted, t, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    root: { containerBackground: { linear: [ground, ground] }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };
const S = system({ ground: "#111111", well: "#262626", ink: "#FFFFFF", gray: "#FFFFFFB3", accent: LIME, muted: "#FFFFFF8C" });
const { t, second, root } = S, WIDE = { maxWidth: "infinity" }, LEFT = { ...WIDE, frameAlign: "leading" };
const muted = (s, font = 13, o = {}) => t(s, font, "regular", { color: S.muted, ...o });
const NARROW = { fontWidth: "condensed" };   // for the names where "Neuer Ansatz" is wider than its place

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

// Values
const num = v => (typeof v === "number" && isFinite(v) ? v : null);
const str = (v, n) => (typeof v === "string" ? v.trim().slice(0, n) : "");
const NUMS = new Map(), numberOf = (locale, o) => { const k = locale + JSON.stringify(o); if (!NUMS.has(k)) NUMS.set(k, new Intl.NumberFormat(locale, o)); return NUMS.get(k); };
const eur = (ctx, v) => v == null ? "–" : numberOf(ctx.locale, { style: "currency", currency: "EUR", signDisplay: "exceptZero", minimumFractionDigits: 0, maximumFractionDigits: Math.abs(v) < 10 ? 1 : 0 }).format(v);
const big = (ctx, v) => v == null ? "–" : Math.abs(v) < 10000 ? eur(ctx, Math.round(v)) : numberOf(ctx.locale, { style: "currency", currency: "EUR", signDisplay: "exceptZero", notation: "compact", minimumFractionDigits: 0, maximumFractionDigits: 1 }).format(v);
const short = (ctx, v) => v == null ? "–" : Math.abs(v) < 10000 ? numberOf(ctx.locale, { signDisplay: "exceptZero", useGrouping: false, maximumFractionDigits: 0 }).format(v) : numberOf(ctx.locale, { signDisplay: "exceptZero", maximumFractionDigits: 1 }).format(v / 1000) + "K";
const tone = v => (v > 0 ? LIME : v < 0 ? CORAL : S.ink);
const whole = v => { const r = Math.round(v || 0); return r ? tone(r) : S.gray; }; // for what shows as whole euros: 0 € is gray
const clock = (ctx, ms) => formatOf(ctx.locale, { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: ctx.timeZone }).format(new Date(ms));
const date = (ctx, ms) => formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: ctx.timeZone }).format(new Date(ms));
const when = (ctx, ms) => !ms ? "" : dayOf(ms, ctx.timeZone) === dayOf(ctx.now, ctx.timeZone) ? clock(ctx, ms) : date(ctx, ms);
const sinceDay = (ctx, s) => { const d = dayOf(s, "UTC"); return isNaN(d) ? "Start" : formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: "UTC" }).format(new Date(d * DAY)); };
const stale = (ctx, d) => !!(d && d.at && ctx.now - d.at > 2 * 3600000);
const own = d => !!(d && d.mode && !/^(Papier|Echt)$/.test(d.mode));

// The strategies, the main one first: each with its name, total and change since the last report
const strats = d => !d ? [{ name: "Trading-Bot", total: null, recent: null }] : [
  { name: own(d) ? d.mode : "Bot gesamt", total: d.total, recent: d.recent, fee: d.fee },
  ...[d.zweite, d.dritte].filter(Boolean).map(z => ({ name: z.name, total: z.total, recent: z.recent, fee: z.fee }))];
const since = (ctx, d) => d && d.recentSince ? "seit " + when(ctx, d.recentSince) : "zuletzt";
// All strategies together, in the person's words: Gesamtplus and Tagesplus. After midnight the old day keeps its date until new data comes
const plus = (head, v) => head + (v < 0 ? "minus" : "plus");
const allWord = (a, tight) => plus("Gesamt", a.total) + (a.n && !(tight && a.total < 0) ? " aller " + a.n : "");
const isToday = (ctx, a) => !a.day || dayOf(a.day, "UTC") === dayOf(ctx.now, ctx.timeZone);
const dayWord = (ctx, a) => isToday(ctx, a) ? plus("Tages", a.today) : "Am " + sinceDay(ctx, a.day);
const plain = s => s.replace(/ \d+(\.\d+)?$/, "");

// Parts
const title = (ctx, d, s, font) => second(s.name, font, { ...LEFT, height: Math.ceil(font * 1.2) });
const value = (ctx, s, size, arrow = 17, apart = false) => HStack({ spacing: arrow < 17 ? 3 : 6, height: apart ? 24 : Math.ceil(size * 1.2), ...LEFT },
  t(big(ctx, s.total), size, "bold", { privacy: true, contentTransition: "numericText", accentable: true, minScale: 0.75, ...(apart ? LEFT : {}) }),
  s.total && arrow ? Icon(s.total > 0 ? "arrow-up-right" : "arrow-down-right", { font: arrow, weight: "bold", color: tone(s.total), label: s.total > 0 ? "im Plus" : "im Minus", privacy: true }) : null);
// What came since the last report; with old data its age (small: in 1 Text, as it holds 6 texts at most)
const change = (ctx, d, s, compact) => {
  const line = { ...LEFT, height: 16 };
  if (s.recent == null) return second(d ? "Nichts Neues" : "Wartet auf Daten", 13, line);
  const amount = t(eur(ctx, Math.round(s.recent)), 13, "semibold", { color: tone(s.recent), privacy: true, fixedSize: true });
  if (stale(ctx, d)) return compact ? second("Stand ist veraltet", 13, line)
    : HStack({ spacing: 4, ...line }, amount, muted("Stand", 13, { fixedSize: true }), Text({ date: d.at, style: "relative", font: 13, color: S.muted, lineLimit: 1 }));
  return compact ? t(eur(ctx, Math.round(s.recent)) + " " + since(ctx, d), 13, "semibold", { color: tone(s.recent), privacy: true, minScale: 0.7, ...line })
    : HStack({ spacing: 4, ...line }, amount, muted(since(ctx, d), 13, { ...LEFT, minScale: 0.7 }));
};
const block = (ctx, d, s, size, compact) => VStack({ align: "leading", spacing: 0, ...LEFT }, title(ctx, d, s, 13), value(ctx, s, size), change(ctx, d, s, compact));
// The 2 sums: the total is the hero, what today brought stands beside it in its color
const sum = (ctx, a, size, o = {}) => t(big(ctx, a.total), size, "bold", { privacy: true, contentTransition: "numericText", accentable: true, minScale: 0.75, height: Math.ceil(size * 1.2), ...LEFT, ...o });
const day = (ctx, a, size, weight, o = {}) => t(a.today == null ? "–" : big(ctx, a.today), size, weight, { color: whole(a.today), privacy: true, contentTransition: "numericText", ...o });
const sums = (ctx, a, size, w, o) => HStack({ align: "top", spacing: 8, ...LEFT, height: 16 + Math.ceil(size * 1.2) },
  VStack({ align: "leading", spacing: 0, ...LEFT }, second(allWord(a, !!o), 13, { ...LEFT, ...o, height: 16 }), sum(ctx, a, size)),
  VStack({ align: "leading", spacing: 0, width: w }, second(dayWord(ctx, a), 13, { ...LEFT, ...o, height: 16 }), day(ctx, a, size, "bold", { ...LEFT, minScale: 0.6, height: Math.ceil(size * 1.2) })));
const delta = (ctx, s) => t(s.recent == null ? "–" : eur(ctx, Math.round(s.recent)), 13, "semibold", { color: whole(s.recent), privacy: true, fixedSize: true, height: 16 });
// Under them 1 line for each strategy: its name, its total and, from medium on, the change since the last report. From 1000 on the rows go without the euro sign
const lines = (ctx, list, h, w) => { const wide = list.some(s => Math.max(Math.abs(s.total || 0), w ? Math.abs(s.recent || 0) : 0) >= 999.5), show = v => wide ? short(ctx, v) : big(ctx, v);
  return list.map(s => HStack({ spacing: 4, ...LEFT, height: h }, second(plain(s.name), 13, { ...LEFT, ...NARROW }), t(show(s.total), 13, "semibold", { privacy: true, fixedSize: true }),
    w ? HStack({ spacing: 0, width: w }, Spacer({ minLength: 0 }), t(s.recent == null ? "–" : show(s.recent), 13, "semibold", { color: whole(s.recent), privacy: true, fixedSize: true })) : null)); };
const badge = (d, font = 17) => Icon(d && d.running === false ? "pause" : d && d.running ? "lightning" : "question", { font, style: "fill", color: d && d.running === false ? CORAL : d && d.running ? LIME : S.gray,
  label: d && d.running === false ? "Bot gestoppt" : d && d.running ? "Bot läuft" : "Status offen" });
const card = (ctx, d, s, i, n) => VStack({ align: "leading", spacing: 2, ...LEFT, padding: 12, background: S.well, cornerRadius: "concentric" },
  HStack({ spacing: 6, ...LEFT, height: 20 }, title(ctx, d, s, 13), i === 0 ? badge(d) : null), value(ctx, s, 28), change(ctx, d, s));
// With three cards a name takes the whole width of its card, so the state of the bot stands in the line under them. All totals have 1 size
const slim = (ctx, d, s, most) => VStack({ align: "leading", spacing: 2, ...LEFT, padding: 8, background: S.well, cornerRadius: "concentric" },
  second(plain(s.name), 13, { ...LEFT, ...NARROW, height: 20 }), value(ctx, s, most < 100 ? 20 : 17, most < 1000 ? 13 : 0, true), delta(ctx, s));
const cards = (ctx, d) => { const list = strats(d), most = Math.max(...list.map(s => Math.abs(Math.round(s.total || 0))));
  return list.length < 3 ? HStack({ spacing: 8, ...LEFT, height: 98 }, list.map((s, i) => card(ctx, d, s, i, list.length)))
    : VStack({ align: "leading", spacing: 4, ...LEFT, height: 100 }, HStack({ spacing: 6, ...LEFT, height: 80 }, list.map(s => slim(ctx, d, s, most))),
        HStack({ spacing: 4, ...LEFT, height: 16 }, badge(d, 13), ...(stale(ctx, d) ? [muted("Stand", 13, { fixedSize: true }), Text({ date: d.at, style: "relative", font: 13, color: S.muted, lineLimit: 1 })]
          : [muted("Änderung " + since(ctx, d), 13, LEFT)]))); };
const track = (c, max, w, h) => ZStack({ align: "bottom", clip: "capsule", width: w, height: h }, Rectangle({ fill: TRACK }),
  c ? Rectangle({ fill: tone(c.eur), height: Math.max(w, Math.min(1, Math.abs(c.eur || 0) / max) * h) }) : null);
const bars = (d, n, w, gap, h) => {
  const list = d ? d.coins.slice(0, n).reverse() : [], max = Math.max(1, ...list.map(c => Math.abs(c.eur || 0)));
  if (!list.length) return VStack({ height: h });
  return ZStack({ privacy: true, label: "Balken der letzten Trades, grün im Plus, rot im Minus", ...LEFT },
    HStack({ spacing: gap, align: "bottom", height: h }, Array.from({ length: n }, (_, i) => track(list[i - n + list.length], max, w, h))));
};
const note = (ctx, d, lines = 2) => HStack({ align: "top", spacing: 8, ...LEFT, height: 18 * lines },
  Icon(d && d.note ? "warning" : "check-circle", { font: 17, color: d && d.note ? LIME : S.gray, label: d && d.note ? "Meldung" : "Keine Meldung" }),
  t(d && d.note ? d.note : "Keine Meldungen", 13, "regular", { color: d && d.note ? S.ink : S.gray, lineLimit: lines, ...LEFT }));
// The new paper variants: the bot sends 1 finished line, shown muted from large on; with no such field nothing shows and the trades get its room
const fresh = (ctx, d) => muted(d.neu, 13, { ...LEFT, ...NARROW, minScale: 0.75, height: 16, privacy: true });
const fact = (ctx, head, v) => HStack({ spacing: 8, ...LEFT, height: 18 }, second(head + (v && v.name ? ": " + v.name : ""), 13, { ...LEFT, minScale: 0.85 }),
  t(v && v.eur != null ? eur(ctx, Math.round(v.eur)) : "–", 13, "semibold", { color: v ? tone(v.eur) : S.gray, privacy: true, fixedSize: true }));
const table = (ctx, d, spacing) => VStack({ align: "leading", spacing, ...LEFT },
  fact(ctx, "Bester Trade", d && d.top), fact(ctx, "Schwächster Trade", d && d.flop),
  d ? fact(ctx, "Alle " + d.alle.n + " mit Gebühr", d.alle.fee != null ? { eur: d.alle.fee } : null) : null,
  strats(d).map(s => fact(ctx, s.name + " mit Gebühr", s.fee != null ? { eur: s.fee } : null)));
const mark = (c, max, h) => ZStack({ align: "bottom", clip: "capsule", width: 6, height: h, privacy: true, label: c.eur > 0 ? "Gewinn" : c.eur < 0 ? "Verlust" : "Null" }, Rectangle({ fill: TRACK }),
  Rectangle({ fill: tone(c.eur), height: Math.max(6, Math.min(1, Math.abs(c.eur || 0) / max) * h) }));
// A name wider than its column (about 1 in 100) takes the room it needs, and the text after it gets smaller
const long = name => [...name].reduce((w, x) => w + (/[a-zäöüß .,'!-]/.test(x) ? 7.2 : 9.4), 0) > 77;
const row = (ctx, c, h, kind, max) => {
  const amount = t(eur(ctx, c.eur), 13, "semibold", { color: tone(c.eur), privacy: true, fixedSize: true });
  const meta = [when(ctx, c.t), c.src].filter(Boolean).join(" · ") || " ";
  const body = kind === "one"
    ? HStack({ spacing: 8, height: h, ...LEFT }, mark(c, max, 20), t(c.name, 13, "semibold", long(c.name) ? { fixedSize: true } : { width: 78, frameAlign: "leading" }), muted(meta, 13, long(c.name) ? { ...LEFT, minScale: 0.75 } : LEFT), amount)
    : kind === "src"
      ? HStack({ spacing: 10, height: h, ...LEFT }, mark(c, max, 30), VStack({ align: "leading", spacing: 4, ...LEFT },
          HStack({ spacing: 8, ...LEFT }, t(c.name, 13, "semibold", LEFT), amount), muted(meta, 13, LEFT)))
      : HStack({ spacing: 8, height: h, ...LEFT }, mark(c, max, 30), VStack({ align: "leading", spacing: 4, ...LEFT },
          t(c.name, 13, "semibold", long(c.name) ? { ...LEFT, ...NARROW, minScale: 0.75 } : LEFT), HStack({ spacing: 0, ...LEFT }, amount, muted(c.t ? " · " + when(ctx, c.t) : "", 13, LEFT))));
  return c.url ? Link(c.url, body) : body;
};
const coins = (ctx, d, title, h, kind, hh = 32) => {
  const head = title && t(title, 17, "semibold", { ...LEFT, minScale: 0.8 }), max = d ? Math.max(1, ...d.coins.map(c => Math.abs(c.eur || 0))) : 1;
  return d && d.coins.length
    ? (title ? List({ id: "coins", spacing: 0 }, Header({ height: hh }, head), d.coins.map(c => row(ctx, c, h, kind, max))) : List({ id: "coins", spacing: 0 }, d.coins.map(c => row(ctx, c, h, kind, max))))
    : VStack({ align: "leading", spacing: 4, ...FULL, frameAlign: "topLeading" }, title ? HStack({ height: hh, ...LEFT }, head) : null,
        HStack({ spacing: 8, ...LEFT }, Icon("hourglass", { font: 17, color: S.gray }), second(d ? "Noch leer" : "Folgt bald", 13, LEFT)));
};

widget = {
  layout: 2,
  initialState: { d: null },
  refreshMinutes: 30,
  async load(ctx) {
    const d = storage.get("data", null);
    if (!d || typeof d !== "object") { ctx.state.d = null; return; }
    const ranked = v => (v && typeof v === "object" && str(v.name, 24) ? { name: str(v.name, 24), eur: num(v.eur), n: num(v.n) } : null);
    const listed = [d, d.zweite, d.dritte].filter(z => z && typeof z === "object");
    const a = d.alle && typeof d.alle === "object" ? d.alle : { n: listed.length, total: listed.reduce((x, z) => x + (num(z.total) || 0), 0) };
    const extra = z => (z && typeof z === "object" && str(z.name, 16) ? { name: str(z.name, 16), since: str(z.since, 24), total: num(z.total), trades: num(z.trades), fee: num(z.fee), recent: num(z.recent) } : null);
    ctx.state.d = {
      at: Date.parse(d.at) || null, mode: str(d.mode, 16) || "Papier", running: typeof d.running === "boolean" ? d.running : null,
      since: str(d.since, 24), total: num(d.total), trades: num(d.trades), fee: num(d.fee),
      recent: num(d.recent), recentSince: Date.parse(d.recentSince) || null, open: num(d.open),
      top: ranked(d.top), flop: ranked(d.flop), note: str(d.note, 60), neu: str(d.neu, 60), zweite: extra(d.zweite), dritte: extra(d.dritte),
      alle: { n: num(a.n), total: num(a.total), today: num(a.heute), day: str(a.tag, 10), fee: num(a.fee) },
      coins: (Array.isArray(d.coins) ? d.coins : []).filter(c => c && typeof c === "object" && str(c.name, 24)).slice(0, 40)
        .map(c => ({ name: str(c.name, 24), src: str(c.src, 20), t: Date.parse(c.t) || null, eur: num(c.eur), url: /^https:\/\/\S+$/.test(str(c.url, 400)) ? str(c.url, 400) : "" })),
    };
  },
  render(ctx) {
    const f = ctx.family, d = ctx.state.d, room = ctx.height - 40, list = strats(d), a = d && d.alle, gap = h => VStack({ height: h });
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 }, ...(!d ? [block(ctx, d, list[0], 20, true)] : [
      second(allWord(a), 13, { ...LEFT, ...NARROW, height: 16 }), sum(ctx, a, 28),
      stale(ctx, d) ? muted("Stand ist veraltet", 13, { ...LEFT, height: 16 })
        : HStack({ spacing: 4, ...LEFT, height: 16 }, second(dayWord(ctx, a), 13, { ...LEFT, ...(a.today < 0 || a.today >= 1000 ? NARROW : {}) }), day(ctx, a, 13, "semibold", { fixedSize: true })),
      gap(5), ...lines(ctx, list, 17)]), Spacer({ minLength: 0 }));
    if (f === "medium") return HStack({ ...root, align: "top", spacing: 14 },
      VStack({ align: "leading", spacing: 0, width: 172, maxHeight: "infinity", frameAlign: "topLeading" }, ...(!d ? [block(ctx, d, list[0], 20)] : [
        sums(ctx, a, 20, 68, NARROW), gap(7),
        muted(stale(ctx, d) ? "Stand ist veraltet" : "Änderung " + since(ctx, d), 13, { ...WIDE, frameAlign: "trailing", height: 16, minScale: 0.7 }), ...lines(ctx, list, 19, 42)])),
      coins(ctx, d, "", Math.floor((room - 24) / 2), "two"));
    const xl = f === "extraLarge", wide = f === "extraWide", three = list.length > 2, neu = !!(d && d.neu);
    // Large and extra large: the line of the new variants stands under the note, in room from the gaps and the Header of the trades; on the iPad it heads the right column
    const g1 = wide ? 8 : 6, g2 = wide ? 6 : 4;
    const head = d ? [sums(ctx, a, 28, 124), gap(g1), cards(ctx, d), gap(g2), note(ctx, d, 1), neu && !wide ? fresh(ctx, d) : null] : [cards(ctx, d), gap(12), note(ctx, d)];
    const used = d ? 50 + g1 + (three ? 100 : 98) + g2 + 18 + (neu && !wide ? 16 : 0) : 98 + 12 + 36;
    const facts = 2 + list.length + (d ? 1 : 0), block2 = facts * 18 + (facts - 1) * 2;
    if (wide) return HStack({ ...root, align: "top", spacing: 32 },
      VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, ...head, gap(12), table(ctx, d, 2)),
      VStack({ align: "leading", spacing: 0, ...FULL }, neu ? fresh(ctx, d) : null, neu ? gap(8) : null, bars(d, 20, 12, 4, 44), gap(12),
        coins(ctx, d, "Letzte Trades", Math.floor((room - 44 - 12 - 32 - (neu ? 24 : 0)) / 4), "src")));
    const top = used + (xl ? 6 + block2 + 8 + 34 : 0), above = xl ? 2 : 4, hh = 24;
    return VStack({ ...root, align: "leading", spacing: 0 }, ...head,
      xl ? gap(6) : null, xl ? table(ctx, d, 2) : null, xl ? gap(8) : null, xl ? bars(d, 20, 11, 4, 34) : null,
      VStack({ padding: { top: above }, ...FULL }, coins(ctx, d, "Letzte Trades", Math.floor((room - top - above - hh) / (xl ? 4 : 3)), "one", hh)));
  },
  lockScreen: {
    circular: ctx => { const d = ctx.state.d; return VStack({ spacing: 0 }, Text("Bot €", { font: 12, lineLimit: 1 }), Text(d ? short(ctx, d.alle.total) : "–", { font: 17, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: true })); },
    rectangular: ctx => { const d = ctx.state.d, a = d && d.alle, s = strats(d)[0]; return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
      Text(d ? plus("Gesamt", a.total) + " " + big(ctx, a.total) : "Trading-Bot", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: !!d }),
      Text(d ? dayWord(ctx, a) + " " + big(ctx, a.today) : "Wartet auf Daten", { font: 15, lineLimit: 1, minScale: 0.6, privacy: true }),
      Text(d ? s.name + " " + big(ctx, s.total) : "Status offen", { font: 15, lineLimit: 1, minScale: 0.6, color: "secondary", privacy: true })); },
    inline: ctx => { const d = ctx.state.d; return Text(d ? "Bot " + big(ctx, d.alle.total) + (isToday(ctx, d.alle) ? ", Tag " + big(ctx, d.alle.today) : "") : "Bot wartet"); },
  },
  extraWide: ctx => widget.render(ctx),
};
