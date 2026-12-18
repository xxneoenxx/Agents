import json, statistics, random, collections, sys
def ci(xs, n=4000, seed=3):
    rnd = random.Random(seed)
    ms = sorted(statistics.mean(rnd.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(0.025 * n)], ms[int(0.975 * n) - 1]
def pf(xs):
    g = sum(x for x in xs if x > 0); l = -sum(x for x in xs if x < 0)
    return g / l if l else float("inf")
for ch in sys.argv[1:]:
    rows = [json.loads(l) for l in open(f"eval_{ch}.jsonl")]
    if ch == "solearlytrending":
        rows = [r for r in rows if "New Trending" in r["text"]]
    st = collections.Counter(r["status"] for r in rows)
    ok = [r for r in rows if r["status"] == "ok"]
    print(f"== {ch}: {len(rows)} Calls, Status {dict(st)}")
    for key, lab in (("plan", "Plan 10 min"), ("h1", "1 h halten"), ("h24", "24 h halten")):
        xs = [r[key] * 100 for r in ok if r.get(key) is not None]
        if len(xs) < 3:
            print(f"   {lab:12s} n={len(xs)} zu wenig"); continue
        lo, hi = ci(xs)
        print(f"   {lab:12s} n={len(xs):3d} | Ø {statistics.mean(xs):+6.1f} % ({lo:+.1f}..{hi:+.1f}) | Median {statistics.median(xs):+6.1f} % | "
              f"im Plus {sum(x > 0 for x in xs)}/{len(xs)} | Profit-Faktor {pf(xs):.2f} | ≤ −80 %: {sum(x <= -80 for x in xs)}")
    pk = [r["peak24"] for r in ok if r.get("peak24")] or [r["peak1h"] for r in ok if r.get("peak1h")]
    if pk:
        print(f"   Hoch nach dem Kauf (24 h bzw. 1 h): Median {statistics.median(pk):.2f}x | ≥ 2x {sum(p >= 2 for p in pk)}/{len(pk)} | ≥ 5x {sum(p >= 5 for p in pk)}/{len(pk)} | max {max(pk):.1f}x")
