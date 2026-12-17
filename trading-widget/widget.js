// Trading-Bot: Ergebnis, letzte Trades mit Coin-Namen und Profit, wichtigste Meldung des Papier-Auto-Traders.
// Die Daten kommen als data.json von einem geplanten Auftrag (storage "data").
const UP = "#7DF5B8", DOWN = "#FFCFC9";
const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o });
  return { ground, well, ink, gray, accent, muted, t, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    root: { containerBackground: { linear: [ground, ground] }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };
const S = system({ ground: { light: "#045A7E", dark: "#003A54" }, well: { light: "#014867", dark: "#012A3E" }, ink: { light: "#FFFFFF", dark: "#FFFFFF" }, gray: { light: "#FFFFFFC7", dark: "#FFFFFFB8" }, accent: { light: "#FED48C", dark: "#FED48C" }, muted: { light: "#FFFFFFBF", dark: "#FFFFFF9E" } });
const { t, second, root } = S, WIDE = { maxWidth: "infinity" }, LEFT = { ...WIDE, frameAlign: "leading" };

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
const int = (ctx, n) => n == null ? "–" : numberOf(ctx.locale, { maximumFractionDigits: 0 }).format(n);
const tone = v => (v > 0 ? UP : v < 0 ? DOWN : S.ink);
const clock = (ctx, ms) => formatOf(ctx.locale, { hour: "2-digit", minute: "2-digit", timeZone: ctx.timeZone }).format(new Date(ms));
const date = (ctx, ms) => formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: ctx.timeZone }).format(new Date(ms));
const when = (ctx, ms) => !ms ? "" : dayOf(ms, ctx.timeZone) === dayOf(ctx.now, ctx.timeZone) ? clock(ctx, ms) : date(ctx, ms);
const sinceDay = (ctx, s) => { const d = dayOf(s, "UTC"); return isNaN(d) ? "Start" : formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: "UTC" }).format(new Date(d * DAY)); };
const stale = (ctx, d) => !!(d && d.at && ctx.now - d.at > 10 * 3600000);
const runText = d => (!d || d.running == null ? "Status offen" : d.running ? "läuft" : "gestoppt");

// Parts
const label = (ctx, d, text, font) => stale(ctx, d)
  ? HStack({ spacing: 4, ...LEFT, height: Math.ceil(font * 1.2) }, second("Stand", font, { fixedSize: true }), Text({ date: d.at, style: "relative", font, color: S.gray, lineLimit: 1 }))
  : second(text, font, { ...LEFT, height: Math.ceil(font * 1.2) });
const heroLine = (ctx, d, size, arrow) => HStack({ spacing: 6, height: Math.ceil(size * 1.2) },
  t(d ? big(ctx, d.total) : "–", size, "bold", { privacy: true, contentTransition: "numericText", accentable: true, minScale: 0.75 }),
  arrow && d && d.total ? Icon(d.total > 0 ? "trend-up" : "trend-down", { font: 17, weight: "bold", color: tone(d.total), label: d.total > 0 ? "im Plus" : "im Minus", privacy: true }) : null);
const change = (ctx, d, font) => d && d.recent != null
  ? HStack({ spacing: 4, ...LEFT }, t(eur(ctx, Math.round(d.recent)), font, "semibold", { color: tone(d.recent), privacy: true, fixedSize: true }), second(d.recentSince ? "seit " + when(ctx, d.recentSince) : "zuletzt", font, LEFT))
  : second(d ? "Nichts Neues" : "Wartet auf Daten", font, LEFT);
const heroRegion = (ctx, d) => HStack({ align: "top", spacing: 12, ...LEFT },
  VStack({ align: "leading", spacing: 0, ...LEFT },
    label(ctx, d, d ? "Gesamt seit " + sinceDay(ctx, d.since) : "Ergebnis gesamt", 15), heroLine(ctx, d, 34, true),
    VStack({ padding: { top: 6 }, ...LEFT }, change(ctx, d, 15))),
  VStack({ align: "trailing", spacing: 4 },
    t(d ? d.mode : "Papier", 13, "semibold", { color: S.accent }),
    t(runText(d), 13, "regular", { color: d && d.running === false ? DOWN : S.gray }),
    second(int(ctx, d ? d.open : null) + " offen", 13)));
const note = (ctx, d) => HStack({ spacing: 8, ...LEFT, height: 20 },
  Icon(d && d.note ? "warning" : "check-circle", { font: 17, color: d && d.note ? S.accent : S.gray, label: d && d.note ? "Meldung" : "Keine Meldung" }),
  t(d && d.note ? d.note : "Keine Meldungen", 13, "regular", { color: d && d.note ? S.ink : S.gray, ...LEFT }));
const fact = (ctx, head, v, tall) => tall
  ? VStack({ align: "leading", spacing: 2, ...LEFT, height: 38 }, second(head + (v && v.name ? ": " + v.name : ""), 15, LEFT),
      t(v && v.eur != null ? eur(ctx, Math.round(v.eur)) + (v.n != null ? " · " + int(ctx, v.n) + " Trades" : "") : "–", 15, "semibold", { color: v ? tone(v.eur) : S.gray, privacy: true, ...LEFT }))
  : HStack({ spacing: 8, ...LEFT, height: 18 }, second(head + (v && v.name ? ": " + v.name : ""), 13, LEFT),
      t(v && v.eur != null ? eur(ctx, Math.round(v.eur)) : "–", 13, "semibold", { color: v ? tone(v.eur) : S.gray, privacy: true, fixedSize: true }));
const table = (ctx, d, tall) => VStack({ align: "leading", spacing: tall ? 16 : 6, ...LEFT },
  fact(ctx, "Beste", d && d.top, tall), fact(ctx, "Schwächste", d && d.flop, tall),
  fact(ctx, "Mit Fomo-Gebühr", d && d.fee != null ? { eur: d.fee, n: d.trades } : null, tall));
const row = (ctx, c, h, wide) => {
  const f = 13, line = { align: "leading", spacing: wide ? 6 : 4, height: h, ...LEFT };
  const value = t(eur(ctx, c.eur), f, "semibold", { color: tone(c.eur), privacy: true, fixedSize: true });
  const body = wide
    ? HStack({ spacing: 8, height: h, ...LEFT }, t(c.name, 13, "semibold", { fixedSize: true }), second([when(ctx, c.t), c.src].filter(Boolean).join(" · ") || " ", 13, LEFT), value)
    : VStack(line, t(c.name, f, "semibold", LEFT), HStack({ spacing: 0, ...LEFT }, value, second(c.t ? " · " + when(ctx, c.t) : "", f, LEFT)));
  return c.url ? Link(c.url, body) : body;
};
const coins = (ctx, d, title, h, wide) => {
  const head = title && t(title, wide ? 17 : 15, "semibold", { ...LEFT, minScale: 0.8 });
  return d && d.coins.length
    ? (title ? List({ id: "coins", spacing: 0 }, Header({ height: 32 }, head), d.coins.map(c => row(ctx, c, h, wide))) : List({ id: "coins", spacing: 0 }, d.coins.map(c => row(ctx, c, h, wide))))
    : VStack({ align: "leading", spacing: 4, ...FULL, frameAlign: "topLeading" }, title ? HStack({ height: 32, ...LEFT }, head) : null,
        HStack({ spacing: 8, ...LEFT }, Icon("hourglass", { font: 17, color: S.gray }), second(d ? "Noch leer" : "Folgt bald", 13, LEFT)));
};

widget = {
  layout: 2,
  initialState: { d: null },
  refreshMinutes: 60,
  async load(ctx) {
    const d = storage.get("data", null);
    if (!d || typeof d !== "object") { ctx.state.d = null; return; }
    const ranked = v => (v && typeof v === "object" && str(v.name, 24) ? { name: str(v.name, 24), eur: num(v.eur), n: num(v.n) } : null);
    ctx.state.d = {
      at: Date.parse(d.at) || null, mode: str(d.mode, 10) || "Papier", running: typeof d.running === "boolean" ? d.running : null,
      since: str(d.since, 24), total: num(d.total), trades: num(d.trades), fee: num(d.fee),
      recent: num(d.recent), recentSince: Date.parse(d.recentSince) || null, open: num(d.open),
      top: ranked(d.top), flop: ranked(d.flop), note: str(d.note, 60),
      coins: (Array.isArray(d.coins) ? d.coins : []).filter(c => c && typeof c === "object" && str(c.name, 24)).slice(0, 40)
        .map(c => ({ name: str(c.name, 24), src: str(c.src, 20), t: Date.parse(c.t) || null, eur: num(c.eur), url: /^https:\/\/\S+$/.test(str(c.url, 400)) ? str(c.url, 400) : "" })),
    };
  },
  render(ctx) {
    const f = ctx.family, d = ctx.state.d, room = ctx.height - 40;
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 },
      VStack({ align: "leading", spacing: 2, ...LEFT }, label(ctx, d, "Bot gesamt", 13), heroLine(ctx, d, 28, false)),
      coins(ctx, d, "Trades", room - 52 - 32, false));
    if (f === "medium") return HStack({ ...root, align: "top", spacing: 16 },
      VStack({ align: "leading", spacing: 0, width: 150, maxHeight: "infinity", frameAlign: "topLeading" },
        label(ctx, d, d ? "Bot seit " + sinceDay(ctx, d.since) : "Bot gesamt", 15), heroLine(ctx, d, 28, false), Spacer({ minLength: 4 }), change(ctx, d, 13),
        second((d ? d.mode : "Papier") + " · " + runText(d), 13, { ...LEFT, padding: { top: 4 } })),
      coins(ctx, d, "", Math.floor((room - 24) / 2), false));
    if (f === "extraWide") return HStack({ ...root, align: "top", spacing: 32 },
      VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, heroRegion(ctx, d), VStack({ padding: { top: 16 }, ...LEFT }, note(ctx, d)), VStack({ padding: { top: 20 }, ...LEFT }, table(ctx, d, true))),
      VStack({ ...FULL }, coins(ctx, d, "Letzte Trades", Math.floor((room - 32) / 7), true)));
    const xl = f === "extraLarge", top = 85 + 12 + 20 + 16 + (xl ? 66 + 16 : 0), rows = xl ? 7 : 4;
    return VStack({ ...root, align: "leading", spacing: 0 },
      heroRegion(ctx, d),
      VStack({ padding: { top: 12 }, ...LEFT }, note(ctx, d)),
      xl ? VStack({ padding: { top: 16 }, ...LEFT }, table(ctx, d, false)) : null,
      VStack({ padding: { top: 16 }, ...FULL }, coins(ctx, d, "Letzte Trades", Math.floor((room - top - 32) / rows), true)));
  },
  lockScreen: {
    circular: ctx => { const d = ctx.state.d; return VStack({ spacing: 0 }, Text("Bot €", { font: 12, lineLimit: 1 }), Text(d ? short(ctx, d.total) : "–", { font: 17, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: true })); },
    rectangular: ctx => { const d = ctx.state.d; return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
      Text("Trading-Bot", { font: 15, weight: "semibold", lineLimit: 1 }),
      Text(d ? big(ctx, d.total) + " seit " + sinceDay(ctx, d.since) : "Wartet auf Daten", { font: 15, lineLimit: 1, minScale: 0.6, privacy: true }),
      Text(d && d.recent != null ? eur(ctx, Math.round(d.recent)) + (d.recentSince ? " seit " + when(ctx, d.recentSince) : "") : runText(d), { font: 15, lineLimit: 1, minScale: 0.6, color: "secondary", privacy: true })); },
    inline: ctx => { const d = ctx.state.d; return Text("Bot " + (d ? big(ctx, d.total) : "wartet")); },
  },
  extraWide: ctx => widget.render(ctx),
};
