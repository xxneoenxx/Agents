"""Verkaufsregeln für die Calls eines Kanals, auf dem echten Kursverlauf (Minutenkerzen 1. Stunde, danach
15-min-Kerzen bis 24 h). Kauf 60 s nach dem Post. „Berührt“: Ziel zählt, sobald das Kerzenhoch es erreicht
(optimistisch, Fomo hat nur Marktorders); „Schluss“: erst wenn eine Kerze darüber schließt, verkauft zum Schlusskurs
(vorsichtig). Liegen Ziel und Stop in derselben Kerze, zählt der Stop. Kosten wie Fomo mit 15 €.
Aufruf: exits.py paths.jsonl"""
import json, sys, statistics, random
sys.path.insert(0, "/home/user/Agents/memecoin-tracker")
from memetracker.analysis import trade_cost
from memetracker.fees import EUR_USD
rows = [json.loads(l) for l in open(sys.argv[1])]
rows = [r for r in rows if r.get("status") == "ok" and r.get("m15") and (r.get("text") is None or "New Trending" in r["text"] or "trend" not in sys.argv[1])]
def series(r):
    t0 = r["ts"] + 60
    m1 = [c for c in r["m1"] if c[0] + 60 > t0]
    last = m1[-1][0] + 60 if m1 else t0
    return [(c[0], c[2], c[3], c[4], 60) for c in m1] + [(c[0], c[2], c[3], c[4], 900) for c in r["m15"] if c[0] >= last]
def run(r, tp, sl, hold, mode):
    e = r["entry"]; end = r["ts"] + 60 + hold
    out = None
    for ts, hi, lo, cl, span in series(r):
        if ts > end:
            break
        if sl is not None and lo <= e * (1 - sl):
            out = min(cl / e - 1, -sl); break
        if tp is not None:
            if mode == "touch" and hi >= e * (1 + tp):
                out = tp; break
            if mode == "close" and cl >= e * (1 + tp):
                out = cl / e - 1; break
        out_last = cl / e - 1
        out = None
        last = out_last
    if out is None:
        cands = [c for c in series(r) if c[0] <= end]
        out = cands[-1][3] / e - 1 if cands else 0.0
    return max(-1.0, out - trade_cost(15 * EUR_USD, r.get("liq_now") or None))
RULES = [("24 h halten", None, None, 86400), ("Ziel 2x, Stop −50 %, max 24 h", 1.0, 0.5, 86400),
         ("Ziel 2x, ohne Stop, max 24 h", 1.0, None, 86400), ("Ziel 3x, Stop −50 %, max 24 h", 2.0, 0.5, 86400),
         ("Ziel +50 %, Stop −30 %, max 1 h", 0.5, 0.3, 3600), ("Ziel +50 %, Stop −25 %, 10 min (Plan)", 0.5, 0.25, 600),
         ("Ziel 5x, Stop −60 %, max 24 h", 4.0, 0.6, 86400)]
def ci(xs, n=3000, seed=2):
    rnd = random.Random(seed)
    ms = sorted(statistics.mean(rnd.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(0.025 * n)], ms[int(0.975 * n) - 1]
print(f"{len(rows)} Calls mit vollem 24-h-Verlauf")
for name, tp, sl, hold in RULES:
    for mode in (("touch", "close") if tp else ("touch",)):
        xs = [run(r, tp, sl, hold, mode) * 100 for r in rows]
        lo, hi = ci(xs)
        g = sum(x for x in xs if x > 0); l = -sum(x for x in xs if x < 0)
        print(f"  {name:38s} {('berührt' if mode == 'touch' else 'Schluss') if tp else '':8s} Ø {statistics.mean(xs):+6.1f} % ({lo:+.1f}..{hi:+.1f}) | "
              f"Median {statistics.median(xs):+6.1f} % | im Plus {sum(x > 0 for x in xs)}/{len(xs)} | PF {g / l if l else 99:.2f}")
