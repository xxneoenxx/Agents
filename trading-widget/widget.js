// Trading-Bot im Stil dunkler Finanz-Karten: zwei Strategien gleich gezeigt (Gesamtergebnis mit Trendpfeil und was seit dem
// letzten Stand dazukam), Balken der letzten Trades, wichtigste Meldung und die letzten Trades mit Coin-Namen.
// Daten: data.json aus der Bot-Sitzung (storage "data"); die zweite Strategie steht unter "zweite".
const LIME = "#8BEA4E", CORAL = "#FF8A80", TRACK = "#FFFFFF26";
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

// Values
const num = v => (typeof v === "number" && isFinite(v) ? v : null);
const str = (v, n) => (typeof v === "string" ? v.trim().slice(0, n) : "");
const NUMS = new Map(), numberOf = (locale, o) => { const k = locale + JSON.stringify(o); if (!NUMS.has(k)) NUMS.set(k, new Intl.NumberFormat(locale, o)); return NUMS.get(k); };
const eur = (ctx, v) => v == null ? "–" : numberOf(ctx.locale, { style: "currency", currency: "EUR", signDisplay: "exceptZero", minimumFractionDigits: 0, maximumFractionDigits: Math.abs(v) < 10 ? 1 : 0 }).format(v);
const big = (ctx, v) => v == null ? "–" : Math.abs(v) < 10000 ? eur(ctx, Math.round(v)) : numberOf(ctx.locale, { style: "currency", currency: "EUR", signDisplay: "exceptZero", notation: "compact", minimumFractionDigits: 0, maximumFractionDigits: 1 }).format(v);
const short = (ctx, v) => v == null ? "–" : Math.abs(v) < 1000 ? numberOf(ctx.locale, { signDisplay: "exceptZero", maximumFractionDigits: 0 }).format(v) : numberOf(ctx.locale, { signDisplay: "exceptZero", maximumFractionDigits: 1 }).format(v / 1000) + "K";
const tone = v => (v > 0 ? LIME : v < 0 ? CORAL : S.ink);
const clock = (ctx, ms) => formatOf(ctx.locale, { hour: "2-digit", minute: "2-digit", timeZone: ctx.timeZone }).format(new Date(ms));
const date = (ctx, ms) => formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: ctx.timeZone }).format(new Date(ms));
const when = (ctx, ms) => !ms ? "" : dayOf(ms, ctx.timeZone) === dayOf(ctx.now, ctx.timeZone) ? clock(ctx, ms) : date(ctx, ms);
const sinceDay = (ctx, s) => { const d = dayOf(s, "UTC"); return isNaN(d) ? "Start" : formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: "UTC" }).format(new Date(d * DAY)); };
const stale = (ctx, d) => !!(d && d.at && ctx.now - d.at > 2 * 3600000);
const own = d => !!(d && d.mode && !/^(Papier|Echt)$/.test(d.mode));

// The strategies, the main one first: each with its name, total and change since the last report
const strats = d => !d ? [{ name: "Trading-Bot", total: null, recent: null }] : [
  { name: own(d) ? d.mode : "Bot gesamt", total: d.total, recent: d.recent, fee: d.fee },
  ...(d.zweite ? [{ name: d.zweite.name, total: d.zweite.total, recent: d.zweite.recent, fee: d.zweite.fee }] : [])];
const since = (ctx, d) => d && d.recentSince ? "seit " + when(ctx, d.recentSince) : "zuletzt";

// Parts
const title = (ctx, d, s, font) => second(s.name, font, { ...LEFT, height: Math.ceil(font * 1.2) });
const value = (ctx, s, size) => HStack({ spacing: 6, height: Math.ceil(size * 1.2), ...LEFT },
  t(big(ctx, s.total), size, "bold", { privacy: true, contentTransition: "numericText", accentable: true, minScale: 0.75 }),
  s.total ? Icon(s.total > 0 ? "arrow-up-right" : "arrow-down-right", { font: 17, weight: "bold", color: tone(s.total), label: s.total > 0 ? "im Plus" : "im Minus", privacy: true }) : null);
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
const badge = d => Icon(d && d.running === false ? "pause" : d && d.running ? "lightning" : "question", { font: 17, style: "fill", color: d && d.running === false ? CORAL : d && d.running ? LIME : S.gray,
  label: d && d.running === false ? "Bot gestoppt" : d && d.running ? "Bot läuft" : "Status offen" });
const card = (ctx, d, s, i, n) => VStack({ align: "leading", spacing: 2, ...LEFT, padding: 12, background: S.well, cornerRadius: "concentric" },
  HStack({ spacing: 6, ...LEFT, height: 20 }, title(ctx, d, s, 13), i === 0 ? badge(d) : null), value(ctx, s, 28), change(ctx, d, s));
const cards = (ctx, d) => { const list = strats(d); return HStack({ spacing: 8, ...LEFT, height: 98 }, list.map((s, i) => card(ctx, d, s, i, list.length))); };
const track = (c, max, w, h) => ZStack({ align: "bottom", clip: "capsule", width: w, height: h }, Rectangle({ fill: TRACK }),
  c ? Rectangle({ fill: tone(c.eur), height: Math.max(w, Math.min(1, Math.abs(c.eur || 0) / max) * h) }) : null);
const bars = (d, n, w, gap, h) => {
  const list = d ? d.coins.slice(0, n).reverse() : [], max = Math.max(1, ...list.map(c => Math.abs(c.eur || 0)));
  return ZStack({ privacy: true, label: list.length ? "Balken der letzten Trades, grün im Plus, rot im Minus" : "Noch keine Trades", ...LEFT },
    HStack({ spacing: gap, align: "bottom", height: h }, Array.from({ length: n }, (_, i) => track(list[i - n + list.length], max, w, h))));
};
const note = (ctx, d) => HStack({ align: "top", spacing: 8, ...LEFT, height: 36 },
  Icon(d && d.note ? "warning" : "check-circle", { font: 17, color: d && d.note ? LIME : S.gray, label: d && d.note ? "Meldung" : "Keine Meldung" }),
  t(d && d.note ? d.note : "Keine Meldungen", 13, "regular", { color: d && d.note ? S.ink : S.gray, lineLimit: 2, ...LEFT }));
const fact = (ctx, head, v) => HStack({ spacing: 8, ...LEFT, height: 18 }, second(head + (v && v.name ? ": " + v.name : ""), 13, LEFT),
  t(v && v.eur != null ? eur(ctx, Math.round(v.eur)) : "–", 13, "semibold", { color: v ? tone(v.eur) : S.gray, privacy: true, fixedSize: true }));
const table = (ctx, d) => VStack({ align: "leading", spacing: 6, ...LEFT },
  fact(ctx, "Bester Trade", d && d.top), fact(ctx, "Schwächster Trade", d && d.flop),
  strats(d).map(s => fact(ctx, s.name + " mit Gebühr", s.fee != null ? { eur: s.fee } : null)));
const mark = (c, max, h) => ZStack({ align: "bottom", clip: "capsule", width: 6, height: h, privacy: true, label: c.eur > 0 ? "Gewinn" : c.eur < 0 ? "Verlust" : "Null" }, Rectangle({ fill: TRACK }),
  Rectangle({ fill: tone(c.eur), height: Math.max(6, Math.min(1, Math.abs(c.eur || 0) / max) * h) }));
const row = (ctx, c, h, kind, max) => {
  const amount = t(eur(ctx, c.eur), 13, "semibold", { color: tone(c.eur), privacy: true, fixedSize: true });
  const body = kind === "one"
    ? HStack({ spacing: 8, height: h, ...LEFT }, mark(c, max, 20), t(c.name, 13, "semibold", { fixedSize: true }), muted(when(ctx, c.t) || " ", 13, LEFT), amount)
    : kind === "src"
      ? HStack({ spacing: 10, height: h, ...LEFT }, mark(c, max, 30), VStack({ align: "leading", spacing: 4, ...LEFT },
          HStack({ spacing: 8, ...LEFT }, t(c.name, 13, "semibold", LEFT), amount), muted([when(ctx, c.t), c.src].filter(Boolean).join(" · ") || " ", 13, LEFT)))
      : HStack({ spacing: 8, height: h, ...LEFT }, mark(c, max, 30), VStack({ align: "leading", spacing: 4, ...LEFT },
          t(c.name, 13, "semibold", LEFT), HStack({ spacing: 0, ...LEFT }, amount, muted(c.t ? " · " + when(ctx, c.t) : "", 13, LEFT))));
  return c.url ? Link(c.url, body) : body;
};
const coins = (ctx, d, title, h, kind) => {
  const head = title && t(title, 17, "semibold", { ...LEFT, minScale: 0.8 }), max = d ? Math.max(1, ...d.coins.map(c => Math.abs(c.eur || 0))) : 1;
  return d && d.coins.length
    ? (title ? List({ id: "coins", spacing: 0 }, Header({ height: 32 }, head), d.coins.map(c => row(ctx, c, h, kind, max))) : List({ id: "coins", spacing: 0 }, d.coins.map(c => row(ctx, c, h, kind, max))))
    : VStack({ align: "leading", spacing: 4, ...FULL, frameAlign: "topLeading" }, title ? HStack({ height: 32, ...LEFT }, head) : null,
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
    const z = d.zweite;
    ctx.state.d = {
      at: Date.parse(d.at) || null, mode: str(d.mode, 10) || "Papier", running: typeof d.running === "boolean" ? d.running : null,
      since: str(d.since, 24), total: num(d.total), trades: num(d.trades), fee: num(d.fee),
      recent: num(d.recent), recentSince: Date.parse(d.recentSince) || null, open: num(d.open),
      top: ranked(d.top), flop: ranked(d.flop), note: str(d.note, 60),
      zweite: z && typeof z === "object" && str(z.name, 16) ? { name: str(z.name, 16), since: str(z.since, 24), total: num(z.total), trades: num(z.trades), fee: num(z.fee), recent: num(z.recent) } : null,
      coins: (Array.isArray(d.coins) ? d.coins : []).filter(c => c && typeof c === "object" && str(c.name, 24)).slice(0, 40)
        .map(c => ({ name: str(c.name, 24), src: str(c.src, 20), t: Date.parse(c.t) || null, eur: num(c.eur), url: /^https:\/\/\S+$/.test(str(c.url, 400)) ? str(c.url, 400) : "" })),
    };
  },
  render(ctx) {
    const f = ctx.family, d = ctx.state.d, room = ctx.height - 40, list = strats(d);
    const stack = compact => VStack({ align: "leading", spacing: 8, ...LEFT }, list.map(s => block(ctx, d, s, 20, compact)));
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 }, stack(true), Spacer({ minLength: 0 }));
    if (f === "medium") return HStack({ ...root, align: "top", spacing: 16 },
      VStack({ align: "leading", spacing: 0, width: 150, maxHeight: "infinity", frameAlign: "topLeading" }, stack(false)),
      coins(ctx, d, "", Math.floor((room - 24) / 2), "two"));
    const xl = f === "extraLarge", wide = f === "extraWide", gap = h => VStack({ height: h });
    const head = [cards(ctx, d), gap(12), note(ctx, d)];
    if (wide) return HStack({ ...root, align: "top", spacing: 32 },
      VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, ...head, gap(12), table(ctx, d), gap(12), bars(d, 20, 12, 4, 44)),
      VStack({ ...FULL }, coins(ctx, d, "Letzte Trades", Math.floor((room - 32) / 5), "src")));
    const top = 98 + 12 + 36 + (xl ? 12 + 90 + 12 + 44 : 0);
    return VStack({ ...root, align: "leading", spacing: 0 }, ...head,
      xl ? gap(12) : null, xl ? table(ctx, d) : null, xl ? gap(12) : null, xl ? bars(d, 20, 11, 4, 44) : null,
      VStack({ padding: { top: 8 }, ...FULL }, coins(ctx, d, "Letzte Trades", Math.floor((room - top - 8 - 32) / (xl ? 5 : 4)), "one")));
  },
  lockScreen: {
    circular: ctx => { const d = ctx.state.d; return VStack({ spacing: 0 }, Text("Bot €", { font: 12, lineLimit: 1 }), Text(d ? short(ctx, d.total) : "–", { font: 17, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: true })); },
    rectangular: ctx => { const d = ctx.state.d, z = d && d.zweite; return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
      Text(z ? (own(d) ? d.mode : "Bot") + " " + big(ctx, d.total) : "Trading-Bot", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: !!z }),
      Text(z ? z.name + " " + big(ctx, z.total) : d ? big(ctx, d.total) + " seit " + sinceDay(ctx, d.since) : "Wartet auf Daten", { font: 15, lineLimit: 1, minScale: 0.6, privacy: true }),
      Text(!d || d.recent == null ? (d ? "Nichts Neues" : "Status offen") : since(ctx, d) + ": " + eur(ctx, Math.round(d.recent)) + (z && z.recent != null ? " / " + eur(ctx, Math.round(z.recent)) : ""),
        { font: 15, lineLimit: 1, minScale: 0.6, color: "secondary", privacy: true })); },
    inline: ctx => { const d = ctx.state.d; return Text((own(d) ? d.mode : "Bot") + " " + (d ? big(ctx, d.total) : "wartet")); },
  },
  extraWide: ctx => widget.render(ctx),
};
