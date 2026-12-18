"""Ausgabe: Terminal-Tabelle, Detailansicht und HTML-Dashboard."""
from __future__ import annotations

import html
import json
import os
import sys
import time
from typing import Any, Dict, Iterable, List, Optional

from .config import CHAINS
from .fees import EUR_USD, fee_rate
from .models import SIGNAL_EMOJI, SIGNAL_LABELS, Evaluation, signal_rank

# ---------------------------------------------------------------------------
# Formatierung
# ---------------------------------------------------------------------------


def usd(x: Optional[float]) -> str:
    if x is None:
        return "–"
    if x >= 1e9:
        return f"${x / 1e9:.2f}B"
    if x >= 1e6:
        return f"${x / 1e6:.2f}M"
    if x >= 1e3:
        return f"${x / 1e3:.0f}k"
    return f"${x:,.0f}"


def price(x: Optional[float]) -> str:
    if x is None:
        return "–"
    if x == 0:
        return "$0"
    if x >= 1:
        return f"${x:,.4f}"
    return f"${x:.10f}".rstrip("0")


def age(minutes: Optional[float]) -> str:
    if minutes is None:
        return "–"
    if minutes < 60:
        return f"{minutes:.0f}m"
    if minutes < 48 * 60:
        return f"{minutes / 60:.0f}h"
    return f"{minutes / 1440:.0f}d"


def count(n: Optional[float]) -> str:
    """Kompakte Anzahl: 950, 1.9k, 12k."""
    if not n:
        return "–"
    if n >= 10_000:
        return f"{n / 1000:.0f}k"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(int(n))


def pct(x: Optional[float]) -> str:
    return "–" if x is None else f"{x:+.0f}%" if abs(x) >= 10 else f"{x:+.1f}%"


def buy_ratio(ev: Evaluation, tf: str = "h1") -> str:
    m = ev.market
    if m.buyers.get(tf) or m.sellers.get(tf):
        b, s = m.buyers.get(tf, 0), m.sellers.get(tf, 0)
    else:
        b, s = m.buys.get(tf, 0), m.sells.get(tf, 0)
    return f"{b / (b + s) * 100:.0f}%" if b + s else "–"


# ---------------------------------------------------------------------------
# Terminal
# ---------------------------------------------------------------------------
class Colors:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def __call__(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text


def make_colors(stream=None) -> Colors:
    stream = stream or sys.stdout
    enabled = hasattr(stream, "isatty") and stream.isatty() and not os.environ.get("NO_COLOR")
    if enabled and os.name == "nt":
        os.system("")  # aktiviert ANSI-Farben in der Windows-Konsole
    return Colors(enabled)


SIGNAL_COLOR = {"STRONG_BUY": "1;92", "BUY": "92", "WATCH": "93", "NEUTRAL": "37", "UNCHECKED": "90", "AVOID": "91"}
FLAG_ICON = {"ok": "✅", "info": "ℹ️ ", "warn": "⚠️ ", "danger": "⛔", "fatal": "☠️ "}


def print_table(evals: List[Evaluation], c: Colors, show_all: bool = False, limit: int = 25) -> None:
    rows = evals if show_all else [e for e in evals if signal_rank(e.signal) >= signal_rank("WATCH")]
    rows = rows[:limit]
    if not rows:
        print(c("Gerade keine Kaufsignale oder Beobachtungs-Kandidaten. "
                "(Mit --alle siehst du alle geprüften Tokens.)", "93"))
        return
    header = (f"{'#':>2}  {'SIGNAL':<19} {'TOKEN':<12} {'CHAIN':<9} {'CHANCE':>6} {'MOM':>4} {'SICH':>4} {'AUFM':>4} "
              f"{'HOLDER':>7} {'MCAP':>8} {'LIQ':>7} {'ALTER':>5} {'1h':>6} {'6h':>7} {'KAUF%':>5}")
    print(c(header, "1"))
    print(c("─" * len(header), "90"))
    for i, ev in enumerate(rows, 1):
        m = ev.market
        safe = "–" if ev.safety_score is None else str(ev.safety_score)
        label = SIGNAL_LABELS[ev.signal]
        holders = ev.attention_facts.get("holders")
        line = (f"{i:>2}  {c(f'{label:<19}', SIGNAL_COLOR[ev.signal])} {('$' + m.symbol)[:12]:<12} "
                f"{CHAINS[m.chain]['label'][:9]:<9} {ev.chance:>6} {ev.momentum:>4} {safe:>4} {ev.attention:>4} "
                f"{count(holders):>7} {usd(m.market_cap):>8} {usd(m.liquidity_usd):>7} {age(m.age_minutes):>5} "
                f"{_colpct(m.change('h1'), c):>6} {_colpct(m.change('h6'), c, 7):>7} {buy_ratio(ev):>5}")
        print(line)
        if signal_rank(ev.signal) >= signal_rank("WATCH"):
            print(c(f"    Adresse: {m.address}", "36"))
            hint = (ev.reasons[:2] or ["–"])
            print(c(f"    + {' · '.join(hint)}", "32"))
            warn = ev.cautions[:1] + [f.text for f in (ev.safety.by_level("danger", "warn") if ev.safety else [])][:2]
            if warn:
                print(c(f"    ! {' · '.join(warn[:2])}", "33"))
            if ev.signal_note:
                print(c(f"    → {ev.signal_note}", "90"))


def _colpct(x: float, c: Colors, width: int = 6) -> str:
    text = f"{pct(x):>{width}}"
    if not c.enabled:
        return text
    return c(text, "92" if x > 0 else "91" if x < 0 else "37")


def buy_deadline(plan: Optional[Dict[str, Any]], now: Optional[float] = None) -> Optional[str]:
    """Uhrzeit (Ortszeit), bis zu der laut Plan gekauft wird, z. B. "14:03:20". Push-Nachrichten kommen manchmal
    verspätet an; mit der Uhrzeit sieht man sofort, wie viel vom Kauf-Fenster noch übrig ist."""
    delay = (plan or {}).get("max_entry_delay_seconds")
    if not delay:
        return None
    now = time.time() if now is None else now
    return time.strftime("%H:%M:%S", time.localtime(now + float(delay)))


def plan_text(plan: Optional[Dict[str, Any]], short: bool = False) -> str:
    """Handelsplan für ein Kaufsignal, z. B. „15 € Einsatz · Ziel +50 % · spätestens nach 10 min verkaufen · …“."""
    if not plan:
        return ""
    tp, sl, hold = plan.get("take_profit_pct"), plan.get("stop_loss_pct"), plan.get("max_hold_minutes")
    delay = plan.get("max_entry_delay_seconds")
    if short:
        parts = [f"Plan: {plan['stake_eur']:g} €"]
        if delay:
            parts.append(f"nur in {delay:g} s kaufen")
        if tp:
            parts.append(f"Ziel +{tp:g} %")
        if hold:
            parts.append(f"spätestens nach {hold:g} min raus" if tp else f"nach {hold:g} min raus")
        if sl:
            parts.append(f"SL −{sl:g} %")
        return " · ".join(parts)
    parts = [f"Plan: {plan['stake_eur']:g} € Einsatz (von {plan['budget_eur']:g} €, max. {plan['max_positions']} "
             "gleichzeitig)"]
    if delay:
        parts.append(f"nur innerhalb von {delay:g} s nach dem Signal kaufen")
    if tp:
        parts.append(f"Ziel +{tp:g} %: dort verkaufen, was darüber geht, entscheidest du")
    if hold:
        parts.append(f"nach {hold:g} min verkaufen" if not tp else f"spätestens nach {hold:g} min verkaufen")
    if sl:
        parts.append(f"Notbremse Stop-Loss −{sl:g} %")
    fee = fee_rate(plan["stake_eur"] * plan.get("eur_usd", EUR_USD))
    fee_txt = f"{2 * fee * 100:.1f}".replace(".", ",")
    parts.append(f"Fomo-Gebühr bei diesem Einsatz ca. {fee_txt} % für Kauf + Verkauf, dazu rund 1 % Börsengebühr im Pool")
    return " · ".join(parts)


def print_stats(stats: Dict[str, Any], c: Colors) -> None:
    sig = stats.get("signals", {})
    print(c(f"Scan: {stats['candidates']} Kandidaten · {stats['with_market_data']} mit Marktdaten · "
            f"{stats['passed_filter']} nach Vorfilter · {stats['safety_checked']} sicherheitsgeprüft · "
            f"{stats['duration_s']} s", "90"))
    parts = [f"{SIGNAL_EMOJI[k]} {SIGNAL_LABELS[k]}: {sig[k]}" for k in
             ("STRONG_BUY", "BUY", "WATCH", "AVOID") if sig.get(k)]
    if parts:
        print(c("Ergebnis: " + " · ".join(parts), "90"))
    market = stats.get("market") or {}
    if market.get("text"):
        color = {"rot": "91", "gelb": "93", "gruen": "92"}.get(market.get("light"), "90")
        print(c(market["text"], color))
    if stats.get("plan") and (sig.get("BUY") or sig.get("STRONG_BUY")):
        print(c(plan_text(stats["plan"]), "90"))


def print_details(ev: Evaluation, c: Colors) -> None:
    m = ev.market
    s = ev.safety
    print(c("═" * 78, "90"))
    title = f"{SIGNAL_EMOJI[ev.signal]} {SIGNAL_LABELS[ev.signal]}  ${m.symbol} ({m.name}) · {CHAINS[m.chain]['label']} · {m.dex}"
    print(c(title, SIGNAL_COLOR[ev.signal]))
    if ev.signal_note:
        print(c(f"   Hinweis: {ev.signal_note}", "90"))
    safe = "–" if s is None else f"{s.score}/100"
    print(f"Chance {ev.chance}/100 · Momentum {ev.momentum}/100 · Sicherheit {safe} · Aufmerksamkeit {ev.attention}/100")
    print(c(f"Adresse: {m.address}", "1;36") + c("   ← in der Fomo-Suche einfügen", "90"))
    if ev.checklist:
        print(c("Signal-Check:", "1"))
        for item in ev.checklist:
            mark = c("  ✅", "32") if item["ok"] else c("  ❌", "91")
            print(f"{mark} {item['label']}: {item['value']}" + c(f"   (nötig {item['need']})", "90"))
    holders = count(ev.attention_facts.get("holders"))
    print(f"Preis {price(m.price_usd)} · MCap {usd(m.market_cap)} · Liquidität {usd(m.liquidity_usd)} · "
          f"Alter {age(m.age_minutes)} · Holder {holders}")
    print("Kurs: " + " · ".join(f"{tf} {pct(m.change(tf))}" for tf in ("m5", "h1", "h6", "h24")))
    print(f"1h: {m.buys.get('h1', 0)} Käufe / {m.sells.get('h1', 0)} Verkäufe"
          + (f" · {m.buyers.get('h1', 0)} Käufer / {m.sellers.get('h1', 0)} Verkäufer" if m.buyers else "")
          + f" · Volumen {usd(m.vol('h1'))} (24h {usd(m.vol('h24'))})")
    if ev.reasons:
        print(c("Was dafür spricht:", "1"))
        for r in ev.reasons:
            print(c(f"  + {r}", "32"))
    if ev.cautions:
        print(c("Markt-Warnungen:", "1"))
        for w in ev.cautions:
            print(c(f"  ! {w}", "33"))
    if s:
        src = ", ".join(s.sources) or "keine Quelle erreichbar"
        print(c(f"Sicherheits-Checks ({src}):", "1"))
        order = {"fatal": 0, "danger": 1, "warn": 2, "info": 3, "ok": 4}
        for f in sorted(s.flags, key=lambda f: order.get(f.level, 9)):
            color = {"fatal": "91", "danger": "91", "warn": "33", "ok": "32"}.get(f.level, "37")
            pen = f"  (−{f.penalty})" if f.penalty else ""
            print(c(f"  {FLAG_ICON.get(f.level, '•')} {f.text}{pen}", color))
        for err in s.errors:
            print(c(f"  (Fehler: {err})", "90"))
    links = {"DexScreener": m.url, **(s.links if s else {})}
    print(c("Links: " + " | ".join(f"{k}: {v}" for k, v in links.items() if v), "90"))


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------
def write_json(path: str, evals: Iterable[Evaluation], stats: Dict[str, Any]) -> None:
    payload = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "stats": stats,
               "tokens": [e.to_dict() for e in evals]}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# HTML-Dashboard
# ---------------------------------------------------------------------------
def _e(x: Any) -> str:
    return html.escape(str(x), quote=True)


def _card(ev: Evaluation) -> str:
    m = ev.market
    s = ev.safety
    safe = s.score if s else None
    flags = ""
    if s:
        order = {"fatal": 0, "danger": 1, "warn": 2, "info": 3, "ok": 4}
        for f in sorted(s.flags, key=lambda f: order.get(f.level, 9)):
            flags += f'<li class="f-{_e(f.level)}">{_e(f.text)}</li>'
    reasons = "".join(f"<li>{_e(r)}</li>" for r in ev.reasons)
    cautions = "".join(f"<li>{_e(w)}</li>" for w in ev.cautions)
    links = {"DexScreener": m.url, **(s.links if s else {})}
    link_html = " ".join(f'<a href="{_e(u)}" target="_blank" rel="noopener noreferrer">{_e(k)}</a>'
                         for k, u in links.items() if u and u.startswith("https://"))
    changes = "".join(
        f'<div><span>{tf}</span><b class="{"up" if m.change(tf) > 0 else "down" if m.change(tf) < 0 else ""}">'
        f"{_e(pct(m.change(tf)))}</b></div>" for tf in ("m5", "h1", "h6", "h24"))

    def bar(label: str, value: Optional[int]) -> str:
        v = 0 if value is None else value
        shown = "–" if value is None else str(value)
        return (f'<div class="bar"><span>{label}</span><div class="track"><i style="width:{v}%"></i></div>'
                f"<b>{shown}</b></div>")

    holders = count(ev.attention_facts.get("holders"))
    note = f'<p class="note">{_e(ev.signal_note)}</p>' if ev.signal_note else ""
    checks = ""
    if ev.checklist:
        rows = "".join(f'<li class="{"c-ok" if it["ok"] else "c-no"}">{_e(it["label"])}: <b>{_e(it["value"])}</b>'
                       f' <small>(nötig {_e(it["need"])})</small></li>' for it in ev.checklist)
        checks = f'<details><summary>Signal-Check</summary><ul class="checks">{rows}</ul></details>'

    img = (f'<img src="{_e(m.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer" '
           f'onerror="this.style.visibility=\'hidden\'">'
           if m.image_url.startswith("https://") else '<div class="ph"></div>')
    return f"""
<article class="card s-{ev.signal}" data-signal="{ev.signal}">
  <header>
    {img}
    <div class="title"><h2>${_e(m.symbol)}</h2><p>{_e(m.name)} · {_e(CHAINS[m.chain]['label'])} · {_e(m.dex)}</p></div>
    <span class="badge">{_e(SIGNAL_LABELS[ev.signal])}</span>
  </header>
  {note}
  <div class="bars">{bar("Chance", ev.chance)}{bar("Momentum", ev.momentum)}{bar("Sicherheit", safe)}{bar("Aufmerks.", ev.attention)}</div>
  {checks}
  <div class="stats">
    <div><span>MCap</span><b>{_e(usd(m.market_cap))}</b></div>
    <div><span>Liquidität</span><b>{_e(usd(m.liquidity_usd))}</b></div>
    <div><span>Alter</span><b>{_e(age(m.age_minutes))}</b></div>
    <div><span>Holder</span><b>{_e(holders)}</b></div>
    <div><span>Käufe 1h</span><b>{_e(buy_ratio(ev))}</b></div>
    <div><span>Vol 1h</span><b>{_e(usd(m.vol("h1")))}</b></div>
  </div>
  <div class="changes">{changes}</div>
  <button class="addr" data-addr="{_e(m.address)}" title="Kopieren und in Fomo einfügen">
    <code>{_e(m.address)}</code><span>Kopieren</span>
  </button>
  {f'<h3>Was dafür spricht</h3><ul class="pos">{reasons}</ul>' if reasons else ''}
  {f'<h3>Markt-Warnungen</h3><ul class="neg">{cautions}</ul>' if cautions else ''}
  {f'<details {"open" if ev.signal in ("STRONG_BUY", "BUY") else ""}><summary>Sicherheits-Checks ({_e(", ".join(s.sources) or "–")})</summary><ul class="flags">{flags}</ul></details>' if s else '<p class="note">Nicht tief geprüft (Momentum zu schwach).</p>'}
  <footer>{link_html}</footer>
</article>"""


HTML_TEMPLATE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{refresh}
<title>Meme-Coin Signale</title>
<style>
:root {{ --bg:#f6f7f9; --card:#fff; --text:#15171a; --muted:#646b75; --line:#e3e6ea;
  --green:#0f9d58; --yellow:#c58a00; --red:#d93025; --grey:#80868b; --track:#e9ecef; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#0e1013; --card:#171a1f; --text:#e8eaed; --muted:#9aa0a6;
  --line:#2a2f36; --green:#34c77b; --yellow:#f2b632; --red:#f06b60; --grey:#8a9099; --track:#262b31; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; }}
.wrap {{ max-width:1280px; margin:0 auto; padding:20px 16px 48px; }}
h1 {{ font-size:22px; margin:0 0 4px; }}
.meta {{ color:var(--muted); margin:0 0 12px; }}
.warn {{ background:color-mix(in srgb, var(--yellow) 14%, transparent); border:1px solid color-mix(in srgb, var(--yellow) 40%, transparent);
  padding:10px 12px; border-radius:10px; margin:0 0 14px; }}
.filters {{ display:flex; gap:8px; flex-wrap:wrap; margin:0 0 16px; }}
.filters button {{ border:1px solid var(--line); background:var(--card); color:var(--text); padding:6px 12px; border-radius:999px; cursor:pointer; }}
.filters button.on {{ background:var(--text); color:var(--bg); }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(330px,1fr)); gap:14px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-left:5px solid var(--grey); border-radius:12px; padding:14px; min-width:0; }}
.s-STRONG_BUY, .s-BUY {{ border-left-color:var(--green); }} .s-WATCH {{ border-left-color:var(--yellow); }} .s-AVOID {{ border-left-color:var(--red); }}
header {{ display:flex; gap:10px; align-items:center; }}
header img, .ph {{ width:40px; height:40px; border-radius:50%; object-fit:cover; background:var(--track); flex:none; }}
.title {{ flex:1; min-width:0; }} .title h2 {{ font-size:17px; margin:0; overflow-wrap:anywhere; }}
.title p {{ margin:0; color:var(--muted); font-size:12px; overflow-wrap:anywhere; }}
.badge {{ font-size:11px; font-weight:700; padding:4px 8px; border-radius:6px; background:var(--track); white-space:nowrap; }}
.s-STRONG_BUY .badge, .s-BUY .badge {{ background:var(--green); color:#fff; }} .s-WATCH .badge {{ background:var(--yellow); color:#111; }}
.s-AVOID .badge {{ background:var(--red); color:#fff; }}
.note {{ color:var(--muted); font-size:12px; margin:8px 0 0; }}
.bars {{ margin:10px 0; display:grid; gap:4px; }}
.bar {{ display:grid; grid-template-columns:74px 1fr 30px; align-items:center; gap:8px; font-size:12px; }}
.bar span {{ color:var(--muted); }} .bar b {{ text-align:right; }}
.track {{ height:6px; background:var(--track); border-radius:3px; overflow:hidden; }} .track i {{ display:block; height:100%; background:var(--text); }}
.stats, .changes {{ display:grid; grid-template-columns:repeat(3,1fr); gap:6px; margin:8px 0; }}
.changes {{ grid-template-columns:repeat(4,1fr); }}
.stats div, .changes div {{ background:var(--bg); border-radius:8px; padding:6px 8px; min-width:0; }}
.stats span, .changes span {{ display:block; color:var(--muted); font-size:11px; }}
.up {{ color:var(--green); }} .down {{ color:var(--red); }}
.addr {{ width:100%; display:flex; gap:8px; align-items:center; justify-content:space-between; border:1px dashed var(--line);
  background:transparent; color:var(--text); border-radius:8px; padding:8px; cursor:pointer; margin:6px 0; text-align:left; }}
.addr code {{ font-size:11px; overflow-wrap:anywhere; min-width:0; }} .addr span {{ font-size:12px; font-weight:600; white-space:nowrap; }}
h3 {{ font-size:12px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); margin:10px 0 4px; }}
ul {{ margin:0; padding-left:18px; }} li {{ margin:2px 0; }}
.pos li::marker {{ color:var(--green); }} .neg li::marker {{ color:var(--yellow); }}
details {{ margin-top:10px; }} summary {{ cursor:pointer; font-weight:600; }}
.flags {{ list-style:none; padding:0; }} .flags li {{ padding-left:22px; position:relative; }}
.flags li::before {{ position:absolute; left:0; }}
.f-ok::before {{ content:"✅"; }} .f-info::before {{ content:"ℹ️"; }} .f-warn::before {{ content:"⚠️"; }}
.f-danger::before {{ content:"⛔"; }} .f-fatal::before {{ content:"☠️"; }}
.f-danger, .f-fatal {{ color:var(--red); }}
.checks {{ list-style:none; padding:0; font-size:13px; }} .checks li {{ padding-left:22px; position:relative; margin:3px 0; }}
.checks li::before {{ position:absolute; left:0; }} .c-ok::before {{ content:"✅"; }} .c-no::before {{ content:"❌"; }}
.checks small {{ color:var(--muted); }}
footer {{ margin-top:10px; display:flex; flex-wrap:wrap; gap:10px; font-size:12px; }}
footer a {{ color:var(--text); }}
.empty {{ color:var(--muted); padding:30px 0; }}
.market {{ border-radius:10px; padding:8px 12px; margin:8px 0; font-size:14px; background:var(--card); }}
.m-rot {{ border-left:4px solid #e5484d; }} .m-gelb {{ border-left:4px solid #f5a524; }}
.m-gruen {{ border-left:4px solid #30a46c; }} .m-unbekannt {{ border-left:4px solid var(--muted); }}
</style>
</head>
<body><div class="wrap">
<h1>Meme-Coin Signale</h1>
<p class="meta">Stand {generated} · {stats_line}</p>
{market}
<p class="warn"><b>Keine Anlageberatung.</b> Die Signale bewerten Momentum und technische Sicherheit – sie sagen keine Kurse voraus.
Meme-Coins können jederzeit 90&nbsp;% und mehr verlieren. Nur Geld einsetzen, dessen Verlust du verkraftest, und immer einen Exit-Plan haben.</p>
<div class="filters">
  <button data-f="buy" class="on">Kaufsignale</button><button data-f="watch">+ Beobachten</button><button data-f="all">Alle</button>
</div>
<div class="grid" id="grid">{cards}</div>
<p class="empty" id="empty" hidden>Gerade keine Kaufsignale – schau unter „+ Beobachten“ oder „Alle“.</p>
</div>
<script>
const rank = {{STRONG_BUY:5, BUY:4, WATCH:3, NEUTRAL:2, UNCHECKED:1, AVOID:0}};
const min = {{buy:4, watch:3, all:0}};
function apply(f) {{
  let shown = 0;
  document.querySelectorAll('.card').forEach(c => {{ const ok = rank[c.dataset.signal] >= min[f]; c.hidden = !ok; if (ok) shown++; }});
  document.getElementById('empty').hidden = shown > 0;
  document.querySelectorAll('.filters button').forEach(b => b.classList.toggle('on', b.dataset.f === f));
  try {{ localStorage.setItem('mt-filter', f); }} catch (e) {{}}
}}
document.querySelectorAll('.filters button').forEach(b => b.addEventListener('click', () => apply(b.dataset.f)));
document.querySelectorAll('.addr').forEach(b => b.addEventListener('click', async () => {{
  const label = b.querySelector('span');
  try {{ await navigator.clipboard.writeText(b.dataset.addr); label.textContent = 'Kopiert ✓'; }}
  catch (e) {{ label.textContent = 'Markieren & kopieren'; }}
  setTimeout(() => label.textContent = 'Kopieren', 1800);
}}));
let start = 'buy'; try {{ start = localStorage.getItem('mt-filter') || 'buy'; }} catch (e) {{}}
apply(start);
</script>
</body></html>
"""


def write_html(path: str, evals: List[Evaluation], stats: Dict[str, Any], refresh_seconds: int = 0) -> None:
    shown = [e for e in evals if e.safety is not None or signal_rank(e.signal) >= signal_rank("WATCH")]
    cards = "".join(_card(e) for e in shown) or '<p class="empty">Keine Tokens gefunden.</p>'
    sig = stats.get("signals", {})
    stats_line = (f"{stats.get('candidates', 0)} Kandidaten · {stats.get('passed_filter', 0)} nach Vorfilter · "
                  f"{stats.get('safety_checked', 0)} sicherheitsgeprüft · "
                  f"{sig.get('STRONG_BUY', 0) + sig.get('BUY', 0)} Kaufsignale · Chains: {', '.join(stats.get('chains', []))}")
    market = stats.get("market") or {}
    market_html = (f'<p class="market m-{_e(market.get("light", "unbekannt"))}">{_e(market["text"])}</p>'
                   if market.get("text") else "")
    if stats.get("plan"):
        market_html += f'<p class="meta">Bei Kaufsignal – {_e(plan_text(stats["plan"]))}</p>'
    refresh = f'<meta http-equiv="refresh" content="{int(refresh_seconds)}">' if refresh_seconds else ""
    page = HTML_TEMPLATE.format(refresh=refresh, generated=_e(time.strftime("%d.%m.%Y %H:%M:%S")),
                                stats_line=_e(stats_line), market=market_html, cards=cards)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
