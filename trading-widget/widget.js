// Trading-Bot im Stil dunkler Finanz-Karten: Ergebnis der Strategie mit Trendpfeil, Balken der letzten Trades,
// zweite Strategie, wichtigste Meldung und die letzten Trades mit Coin-Namen. Daten: data.json aus der Bot-Sitzung (storage "data").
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
const int = (ctx, n) => n == null ? "–" : numberOf(ctx.locale, { maximumFractionDigits: 0 }).format(n);
const tone = v => (v > 0 ? LIME : v < 0 ? CORAL : S.ink);
const clock = (ctx, ms) => formatOf(ctx.locale, { hour: "2-digit", minute: "2-digit", timeZone: ctx.timeZone }).format(new Date(ms));
const date = (ctx, ms) => formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: ctx.timeZone }).format(new Date(ms));
const when = (ctx, ms) => !ms ? "" : dayOf(ms, ctx.timeZone) === dayOf(ctx.now, ctx.timeZone) ? clock(ctx, ms) : date(ctx, ms);
const sinceDay = (ctx, s) => { const d = dayOf(s, "UTC"); return isNaN(d) ? "Start" : formatOf(ctx.locale, { day: "2-digit", month: "2-digit", timeZone: "UTC" }).format(new Date(d * DAY)); };
const stale = (ctx, d) => !!(d && d.at && ctx.now - d.at > 2 * 3600000);
const own = d => !!(d && d.mode && !/^(Papier|Echt)$/.test(d.mode));
const runText = d => (!d || d.running == null ? "Status offen" : d.running ? "läuft" : "gestoppt");

// Parts
const label = (ctx, d, text, font) => stale(ctx, d)
  ? HStack({ spacing: 4, ...LEFT, height: Math.ceil(font * 1.2) }, second("Stand", font, { fixedSize: true }), Text({ date: d.at, style: "relative", font, color: S.gray, lineLimit: 1 }))
  : second(text, font, { ...LEFT, height: Math.ceil(font * 1.2) });
const heroLine = (ctx, d, size) => HStack({ spacing: 6, height: Math.ceil(size * 1.2), ...LEFT },
  t(d ? big(ctx, d.total) : "–", size, "bold", { privacy: true, contentTransition: "numericText", accentable: true, minScale: 0.75 }),
  d && d.total ? Icon(d.total > 0 ? "arrow-up-right" : "arrow-down-right", { font: 17, weight: "bold", color: tone(d.total), label: d.total > 0 ? "im Plus" : "im Minus", privacy: true }) : null);
const change = (ctx, d, font) => d && d.recent != null
  ? HStack({ spacing: 4, ...LEFT }, t(eur(ctx, Math.round(d.recent)), font, "semibold", { color: tone(d.recent), privacy: true, fixedSize: true }), second(d.recentSince ? "seit " + when(ctx, d.recentSince) : "zuletzt", font, LEFT))
  : second(d ? "Nichts Neues" : "Wartet auf Daten", font, LEFT);
const badge = d => Icon(d && d.running === false ? "pause" : d && d.running ? "lightning" : "question", { font: 17, style: "fill", color: d && d.running === false ? CORAL : d && d.running ? LIME : S.gray,
  width: 28, height: 28, background: S.well, clip: "circle", label: d && d.running === false ? "Bot gestoppt" : d && d.running ? "Bot läuft" : "Status offen" });
const track = (c, max, w, h) => ZStack({ align: "bottom", clip: "capsule", width: w, height: h }, Rectangle({ fill: TRACK }),
  c ? Rectangle({ fill: tone(c.eur), height: Math.max(w, Math.min(1, Math.abs(c.eur || 0) / max) * h) }) : null);
const bars = (d, n, w, gap, h) => {
  const list = d ? d.coins.slice(0, n).reverse() : [], max = Math.max(1, ...list.map(c => Math.abs(c.eur || 0)));
  return ZStack({ privacy: true, label: list.length ? "Balken der letzten Trades, grün im Plus, rot im Minus" : "Noch keine Trades" },
    HStack({ spacing: gap, align: "bottom", height: h }, Array.from({ length: n }, (_, i) => track(list[i - n + list.length], max, w, h))));
};
const twoShort = (ctx, d, font, h) => d && d.zweite ? HStack({ spacing: 6, ...LEFT, height: h }, second(d.zweite.name, font, { fixedSize: true }),
  t(big(ctx, d.zweite.total), font, "semibold", { color: tone(d.zweite.total), privacy: true, fixedSize: true })) : null;
const twoLine = (ctx, d) => { const z = d && d.zweite; return z ? HStack({ spacing: 6, ...LEFT, height: 18 }, t(z.name, 13, "semibold", { fixedSize: true }),
  t(big(ctx, z.total), 13, "semibold", { color: tone(z.total), privacy: true, fixedSize: true }), muted("· Gebühr", 13, { fixedSize: true }),
  t(big(ctx, z.fee), 13, "semibold", { color: tone(z.fee), privacy: true, ...LEFT })) : null; };
const twoBlock = (ctx, d) => { const z = d && d.zweite; return z ? VStack({ align: "leading", spacing: 4, ...LEFT, height: 36 },
  HStack({ spacing: 6, ...LEFT }, t(z.name, 13, "semibold", { fixedSize: true }), muted(z.since ? "seit " + sinceDay(ctx, z.since) : "", 13, LEFT),
    t(big(ctx, z.total), 13, "semibold", { color: tone(z.total), privacy: true, fixedSize: true })),
  second("mit Gebühr " + big(ctx, z.fee) + " · " + int(ctx, z.trades) + " Trades", 13, { ...LEFT, privacy: true })) : null; };
const note = (ctx, d) => HStack({ align: "top", spacing: 8, ...LEFT, height: 36 },
  Icon(d && d.note ? "warning" : "check-circle", { font: 17, color: d && d.note ? LIME : S.gray, label: d && d.note ? "Meldung" : "Keine Meldung" }),
  t(d && d.note ? d.note : "Keine Meldungen", 13, "regular", { color: d && d.note ? S.ink : S.gray, lineLimit: 2, ...LEFT }));
const topBlock = (ctx, d, text) => HStack({ align: "top", spacing: 12, ...LEFT, height: 77 },
  VStack({ align: "leading", spacing: 0, ...LEFT }, label(ctx, d, text, 15), heroLine(ctx, d, 34), change(ctx, d, 15)),
  VStack({ align: "trailing", spacing: 4 }, badge(d), bars(d, 7, 8, 4, 45)));
const fact = (ctx, head, v, extra) => HStack({ spacing: 8, ...LEFT, height: 18 }, second(head + (v && v.name ? ": " + v.name : ""), 13, LEFT),
  t(v && v.eur != null ? eur(ctx, Math.round(v.eur)) + (extra || "") : "–", 13, "semibold", { color: v ? tone(v.eur) : S.gray, privacy: true, fixedSize: true }));
const table = (ctx, d) => VStack({ align: "leading", spacing: 6, ...LEFT },
  fact(ctx, "Bester Trade", d && d.top), fact(ctx, "Schwächster Trade", d && d.flop),
  fact(ctx, "Mit Fomo-Gebühr", d && d.fee != null ? { eur: d.fee } : null, d && d.trades != null ? " · " + int(ctx, d.trades) + " Trades" : ""));
const mark = (c, max, h) => ZStack({ align: "bottom", clip: "capsule", width: 6, height: h, privacy: true, label: c.eur > 0 ? "Gewinn" : c.eur < 0 ? "Verlust" : "Null" }, Rectangle({ fill: TRACK }),
  Rectangle({ fill: tone(c.eur), height: Math.max(6, Math.min(1, Math.abs(c.eur || 0) / max) * h) }));
const row = (ctx, c, h, kind, max) => {
  const value = t(eur(ctx, c.eur), 13, "semibold", { color: tone(c.eur), privacy: true, fixedSize: true });
  const body = kind === "one"
    ? HStack({ spacing: 8, height: h, ...LEFT }, mark(c, max, 20), t(c.name, 13, "semibold", { fixedSize: true }), muted(when(ctx, c.t) || " ", 13, LEFT), value)
    : kind === "src"
      ? HStack({ spacing: 10, height: h, ...LEFT }, mark(c, max, 30), VStack({ align: "leading", spacing: 4, ...LEFT },
          HStack({ spacing: 8, ...LEFT }, t(c.name, 13, "semibold", LEFT), value), muted([when(ctx, c.t), c.src].filter(Boolean).join(" · ") || " ", 13, LEFT)))
      : HStack({ spacing: 8, height: h, ...LEFT }, mark(c, max, 30), VStack({ align: "leading", spacing: 4, ...LEFT },
          t(c.name, 13, "semibold", LEFT), HStack({ spacing: 0, ...LEFT }, value, muted(c.t ? " · " + when(ctx, c.t) : "", 13, LEFT))));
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
    const f = ctx.family, d = ctx.state.d, room = ctx.height - 40, two = !!(d && d.zweite);
    const name = d ? (own(d) ? d.mode : "Bot gesamt") : "Trading-Bot";
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 },
      label(ctx, d, name, 13), heroLine(ctx, d, 28),
      coins(ctx, d, "", room - 16 - 34 - 24, "two"));
    if (f === "medium") return HStack({ ...root, align: "top", spacing: 16 },
      VStack({ align: "leading", spacing: 0, width: 150, maxHeight: "infinity", frameAlign: "topLeading" },
        label(ctx, d, own(d) || !d ? name : "Bot seit " + sinceDay(ctx, d.since), 15), heroLine(ctx, d, 28),
        Spacer({ minLength: 4 }),
        two ? VStack({ align: "leading", spacing: 8, ...LEFT }, second(d.zweite.name, 15, LEFT),
          t(big(ctx, d.zweite.total), 15, "semibold", { color: tone(d.zweite.total), privacy: true, ...LEFT }))
          : VStack({ align: "leading", spacing: 8, ...LEFT }, change(ctx, d, 13),
            muted((own(d) ? "seit " + sinceDay(ctx, d.since) + " · " : d ? d.mode + " · " : "") + runText(d), 13, LEFT))),
      coins(ctx, d, "", Math.floor((room - 24) / 2), "two"));
    const xl = f === "extraLarge", wide = f === "extraWide", text = d ? (own(d) ? d.mode : "Gesamt") + " seit " + sinceDay(ctx, d.since) : name;
    const gap = h => VStack({ height: h }), block = xl || wide;
    const head = [topBlock(ctx, d, text),
      two ? gap(8) : null, two ? (block ? twoBlock(ctx, d) : twoLine(ctx, d)) : null,
      gap(8), note(ctx, d)];
    const top = 77 + (two ? 8 + (block ? 36 : 18) : 0) + 8 + 36;
    if (wide) return HStack({ ...root, align: "top", spacing: 32 },
      VStack({ align: "leading", spacing: 0, ...FULL, frameAlign: "topLeading" }, ...head, gap(12), table(ctx, d)),
      VStack({ ...FULL }, coins(ctx, d, "Letzte Trades", Math.floor((room - 32) / 5), "src")));
    return VStack({ ...root, align: "leading", spacing: 0 }, ...head,
      xl ? gap(12) : null, xl ? table(ctx, d) : null,
      VStack({ padding: { top: 8 }, ...FULL }, coins(ctx, d, "Letzte Trades", Math.floor((room - top - (xl ? 78 : 0) - 8 - 32) / (xl ? 6 : 4)), "one")));
  },
  lockScreen: {
    circular: ctx => { const d = ctx.state.d; return VStack({ spacing: 0 }, Text("Bot €", { font: 12, lineLimit: 1 }), Text(d ? short(ctx, d.total) : "–", { font: 17, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: true })); },
    rectangular: ctx => { const d = ctx.state.d, z = d && d.zweite; return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" },
      Text(z ? (own(d) ? d.mode : "Bot") + " " + big(ctx, d.total) : "Trading-Bot", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6, privacy: !!z }),
      Text(z ? z.name + " " + big(ctx, z.total) : d ? big(ctx, d.total) + " seit " + sinceDay(ctx, d.since) : "Wartet auf Daten", { font: 15, lineLimit: 1, minScale: 0.6, privacy: true }),
      Text(d && d.recent != null ? eur(ctx, Math.round(d.recent)) + (d.recentSince ? " seit " + when(ctx, d.recentSince) : "") : runText(d), { font: 15, lineLimit: 1, minScale: 0.6, color: "secondary", privacy: true })); },
    inline: ctx => { const d = ctx.state.d; return Text((own(d) ? d.mode : "Bot") + " " + (d ? big(ctx, d.total) : "wartet")); },
  },
  extraWide: ctx => widget.render(ctx),
};
