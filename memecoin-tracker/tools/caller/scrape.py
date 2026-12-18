"""Öffentliche Telegram-Kanäle (Web-Ansicht t.me/s/KANAL) rückwärts lesen und Calls herausziehen.
Call = Post mit Solana-Vertragsadresse (im Text oder in Links zu solscan/dexscreener/birdeye/pump.fun …) oder,
falls keine Adresse, mit $TICKER (wird später aufgelöst). Aufruf: scrape.py KANAL STUNDEN > calls_KANAL.jsonl"""
import html, json, re, sys, time, urllib.request
ch, hours = sys.argv[1], float(sys.argv[2])
B58 = r"[1-9A-HJ-NP-Za-km-z]{32,44}"
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")
def parse(page):
    out = []
    for pid, body in re.findall(r'data-post="[^/]+/(\d+)"(.*?)(?=data-post="|\Z)', page, re.S):
        t = re.findall(r'<time datetime="([^"]+)"', body)
        if not t:
            continue
        ts = time.mktime(time.strptime(t[0][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
        text_html = "".join(re.findall(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', body, re.S))
        text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<br\s*/?>", "\n", text_html)))
        links = [html.unescape(h) for h in re.findall(r'href="([^"]+)"', body)]
        cas = []
        for l in links:
            m = re.search(r"(?:solscan\.io/token/|dexscreener\.com/solana/|birdeye\.so/token/|pump\.fun/(?:coin/)?|gmgn\.ai/sol/token/|photon-sol\.tinyastro\.io/[a-z]+/lp/|soulterminal\.ai/token/|axiom\.trade/meme/)(" + B58 + ")", l)
            if m:
                cas.append(m.group(1))
        text_cas = re.findall(r"(?<![A-Za-z0-9])(" + B58 + r")(?![A-Za-z0-9])", text)
        # Adressen aus dem Text zuerst; DexScreener-Links enthalten oft die Pool-Adresse in Kleinbuchstaben (unbrauchbar)
        cas = text_cas + [c for c in cas if not (c.islower() or c.isdigit())]
        seen = []
        for c in cas:
            if c not in seen and not c.startswith("http"):
                seen.append(c)
        tickers = re.findall(r"\$([A-Za-z][A-Za-z0-9=._-]{1,14})", text)
        out.append({"id": int(pid), "ts": ts, "cas": seen[:3], "tickers": tickers[:5], "text": re.sub(r"\s+", " ", text)[:400]})
    return out
posts, before, cutoff = {}, None, time.time() - hours * 3600
for _ in range(400):
    url = f"https://t.me/s/{ch}" + (f"?before={before}" if before else "")
    try:
        page = get(url)
    except Exception as exc:
        print("Fehler", url, exc, file=sys.stderr); time.sleep(5); continue
    got = parse(page)
    if not got:
        break
    for p in got:
        posts[p["id"]] = p
    oldest = min(p["id"] for p in got)
    if min(p["ts"] for p in got) < cutoff or oldest <= 1 or oldest == before:
        break
    before = oldest
    time.sleep(1.5)
for p in sorted(posts.values(), key=lambda x: x["id"]):
    if p["ts"] >= cutoff:
        print(json.dumps({**p, "channel": ch}, ensure_ascii=False))
print(f"{ch}: {sum(1 for p in posts.values() if p['ts'] >= cutoff)} Posts in {hours:g} h", file=sys.stderr)
