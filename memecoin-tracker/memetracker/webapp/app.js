/* Meme Radar – iPhone-Web-App für den Meme-Coin-Tracker. Kein Framework, keine Abhängigkeiten. */
'use strict';

// ---------------------------------------------------------------------------
// Grundlagen
// ---------------------------------------------------------------------------
const $ = (sel, el = document) => el.querySelector(sel);
const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const safeUrl = (u) => (typeof u === 'string' && u.startsWith('https://') ? u : '');

const RANK = { STRONG_BUY: 5, BUY: 4, WATCH: 3, NEUTRAL: 2, UNCHECKED: 1, AVOID: 0 };
const LABEL = { STRONG_BUY: 'STARKES KAUFSIGNAL', BUY: 'KAUFSIGNAL', WATCH: 'BEOBACHTEN', NEUTRAL: 'NEUTRAL',
  UNCHECKED: 'UNGEPRÜFT', AVOID: 'MEIDEN' };
const SHORT = { STRONG_BUY: 'STARK', BUY: 'KAUFEN', WATCH: 'BEOBACHTEN', NEUTRAL: 'NEUTRAL', UNCHECKED: 'UNGEPRÜFT',
  AVOID: 'MEIDEN' };
const FILTERS = [['buy', 'Kaufsignale', 4], ['watch', '+ Beobachten', 3], ['all', 'Alle', 0]];
const LEVEL_ORDER = { fatal: 0, danger: 1, warn: 2, info: 3, ok: 4 };

const store = {
  get(k, d = null) { try { const v = localStorage.getItem(k); return v == null ? d : v; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* privat-Modus */ } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { /* egal */ } },
};

const S = {
  data: null, error: null, loading: false, filter: store.get('filter', 'buy'),
  tokenCache: {}, tokenLoading: {}, newsOpen: false, bilanz: null, bilanzAt: 0, bilanzLoading: false,
  journal: null, journalAt: 0, journalBusy: false,
  check: { address: '', chain: '', loading: false, result: null, error: null },
  push: { key: null, state: null, busy: false },
};

const isStandalone = () => window.navigator.standalone === true || matchMedia('(display-mode: standalone)').matches;
const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent)
  || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const normKey = (k) => String(k || '').toUpperCase().replace(/[^A-Z0-9]/g, '');

// Zugangsschlüssel aus dem Link (?key=…) übernehmen und aus der Adresszeile entfernen
(function takeKeyFromUrl() {
  const url = new URL(location.href);
  const key = url.searchParams.get('key');
  if (key) {
    store.set('key', normKey(key));
    url.searchParams.delete('key');
    history.replaceState(null, '', url.pathname + (url.search || '') + (url.hash || '#/signale'));
  }
})();

// ---------------------------------------------------------------------------
// Formatierung
// ---------------------------------------------------------------------------
function usd(x) {
  if (x == null) return '–';
  if (x >= 1e9) return `$${(x / 1e9).toFixed(2)}B`;
  if (x >= 1e6) return `$${(x / 1e6).toFixed(2)}M`;
  if (x >= 1e3) return `$${Math.round(x / 1e3)}k`;
  return `$${Math.round(x)}`;
}
function price(x) {
  if (x == null) return '–';
  if (x === 0) return '$0';
  if (x >= 1) return `$${x.toLocaleString('de-DE', { maximumFractionDigits: 4 })}`;
  return `$${x.toPrecision(4).replace(/0+$/, '')}`;
}
function pct(x) {
  if (x == null) return '–';
  const s = Math.abs(x) >= 10 ? Math.round(x).toString() : x.toFixed(1);
  return `${x > 0 ? '+' : ''}${s.replace('.', ',')} %`;
}
function age(min) {
  if (min == null) return '–';
  if (min < 60) return `${Math.round(min)} min`;
  if (min < 2880) return `${Math.round(min / 60)} h`;
  return `${Math.round(min / 1440)} T`;
}
function ago(ts) {
  if (!ts) return 'noch nie';
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return 'gerade eben';
  if (s < 3600) return `vor ${Math.round(s / 60)} min`;
  return `vor ${Math.round(s / 3600)} h`;
}
const cls = (x) => (x > 0 ? 'up' : x < 0 ? 'down' : '');
function buyRatio(t, tf = 'h1') {
  const ub = (t.buyers || {})[tf], us = (t.sellers || {})[tf];
  const b = ub || us ? ub || 0 : (t.buys || {})[tf] || 0;
  const s = ub || us ? us || 0 : (t.sells || {})[tf] || 0;
  return b + s ? `${Math.round((b / (b + s)) * 100)} %` : '–';
}
function count(n) {
  if (!n) return '–';
  if (n >= 10000) return `${Math.round(n / 1000)}k`;
  if (n >= 1000) return `${(n / 1000).toFixed(1).replace('.', ',')}k`;
  return String(n);
}
function score(label, v) {
  return `<div class="score"><span>${label}</span><div class="sv"><b>${v == null ? '–' : esc(v)}</b>${meter(v)}</div></div>`;
}
function meter(v) {
  const n = v == null ? 0 : v;
  const level = v == null ? '' : n >= 70 ? 'hi' : n >= 50 ? 'mid' : 'lo';
  return `<div class="meter ${level}"><i style="width:${Math.max(0, Math.min(100, n))}%"></i></div>`;
}

// ---------------------------------------------------------------------------
// Server-API
// ---------------------------------------------------------------------------
class AuthError extends Error {}

async function api(path, { method = 'GET', body } = {}) {
  const headers = { 'X-Access-Key': store.get('key', '') };
  if (body) headers['Content-Type'] = 'application/json';
  let res;
  try {
    res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined, cache: 'no-store' });
  } catch (e) {
    throw new Error('Server nicht erreichbar – läuft der Tracker?');
  }
  if (res.status === 401) throw new AuthError('Zugangsschlüssel ungültig');
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Fehler ${res.status}`);
  return data;
}

function handleError(e) {
  if (e instanceof AuthError) {
    store.del('key');
    render();
    toast('Zugangsschlüssel ungültig – bitte neu eingeben');
    return true;
  }
  return false;
}

async function loadSignals({ quiet = false } = {}) {
  if (S.loading || !store.get('key')) return;
  S.loading = true;
  $('#refresh').classList.add('spin');
  try {
    S.data = await api('/api/signals');
    S.error = null;
    updateBadge();
  } catch (e) {
    if (!handleError(e)) S.error = e.message;
    if (!quiet && !(e instanceof AuthError)) toast(e.message);
  } finally {
    S.loading = false;
    $('#refresh').classList.remove('spin');
    const r = route().name;
    if (r === 'signale' || r === 'token') render();
    else updateStatus();
  }
}

function updateBadge() {
  if (!('setAppBadge' in navigator) || !S.data) return;
  const n = (S.data.tokens || []).filter((t) => RANK[t.signal] >= 4).length;
  (n ? navigator.setAppBadge(n) : navigator.clearAppBadge()).catch(() => {});
}

// ---------------------------------------------------------------------------
// Routing
// ---------------------------------------------------------------------------
function route() {
  const parts = (location.hash || '#/signale').replace(/^#\/?/, '').split('/');
  return { name: parts[0] || 'signale', args: parts.slice(1).map((p) => decodeURIComponent(p)) };
}

window.addEventListener('hashchange', () => { render(); window.scrollTo(0, 0); });

// ---------------------------------------------------------------------------
// Rendering
// ---------------------------------------------------------------------------
function render() {
  const view = $('#view');
  const hasKey = !!store.get('key');
  $('#tabs').hidden = !hasKey;
  $('#refresh').hidden = !hasKey;
  if (!hasKey) {
    $('#title').textContent = 'Meme Radar';
    $('#back').hidden = true;
    $('#status').textContent = 'Nicht verbunden';
    view.innerHTML = viewSetup();
    return;
  }
  const r = route();
  const tab = r.name === 'token' ? (r.args[2] === 'b' ? 'bilanz' : r.args[2] === 'p' ? 'pruefen' : 'signale') : r.name;
  document.querySelectorAll('.tabs a').forEach((a) => a.classList.toggle('on', a.dataset.tab === tab));
  $('#back').hidden = r.name !== 'token';
  const titles = { signale: 'Signale', pruefen: 'Token prüfen', bilanz: 'Bilanz', auto: 'Auto-Trader (Papier)', einstellungen: 'Einstellungen' };
  if (r.name === 'token') view.innerHTML = viewToken(r.args[0], r.args[1]);
  else if (r.name === 'pruefen') view.innerHTML = viewCheck();
  else if (r.name === 'bilanz') view.innerHTML = viewBilanz();
  else if (r.name === 'auto') view.innerHTML = viewAuto();
  else if (r.name === 'einstellungen') view.innerHTML = viewSettings();
  else view.innerHTML = viewSignals();
  if (r.name !== 'token') $('#title').textContent = titles[r.name] || 'Signale';
  updateStatus();
}

function updateStatus() {
  const el = $('#status');
  if (!S.data) { el.innerHTML = S.error ? `<span class="dot err"></span>${esc(S.error)}` : 'Lade …'; return; }
  const d = S.data;
  let next = '';
  if (d.scanning) next = ' · scannt gerade …';
  else if (d.next_scan_at) {
    const s = Math.round(d.next_scan_at - Date.now() / 1000);
    next = s > 0 ? ` · nächster Scan in ${s} s` : ' · Scan startet …';
  }
  const dq = (d.stats && d.stats.data_quality) || {};
  const dot = S.error || d.last_error ? 'err' : dq.warning ? 'warn' : d.scanning ? 'busy' : '';
  const text = S.error || (d.last_error ? `Letzter Scan fehlgeschlagen: ${d.last_error}` : `Aktualisiert ${ago(d.generated_at)}${next}`)
    + (!S.error && !d.last_error && dq.warning ? ` · Datenlage: ${dq.warning}` : '');
  el.innerHTML = `<span class="dot ${dot}"></span>${esc(text)}`;
}

function tokenHref(t, origin = '') {
  return `#/token/${encodeURIComponent(t.chain)}/${encodeURIComponent(t.address)}${origin ? `/${origin}` : ''}`;
}

function avatar(t) {
  const src = safeUrl(t.image_url);
  const letter = esc((String(t.symbol || '?').match(/[A-Za-z0-9]/) || ['?'])[0].toUpperCase());
  return `<div class="avatar"><span>${letter}</span>${src
    ? `<img src="${esc(src)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-fallback>` : ''}</div>`;
}

function card(t) {
  const reason = (t.reasons || [])[0];
  return `
  <a class="card s-${esc(t.signal)}" href="${tokenHref(t)}">
    <div class="row">
      ${avatar(t)}
      <div class="name"><b>$${esc(t.symbol)}</b><small>${esc(t.name)} · ${esc(t.chain_label)}</small></div>
      <span class="badge">${esc(SHORT[t.signal] || t.signal)}</span>
    </div>
    ${t.risk && t.risk.rug_rate ? `<div class="risk r-${esc(t.risk.level)}">Rug-Risiko ${esc(t.risk.level)}</div>` : ''}
    <div class="scores">
      ${score('Momentum', t.momentum)}${score('Sicherheit', t.safety)}${score('Aufmerksamkeit', t.attention)}
    </div>
    <div class="metrics">
      <span>Chance <b>${esc(t.chance)}</b></span><span>Holder <b>${count(t.holders)}</b></span>
      <span>MCap <b>${usd(t.market_cap)}</b></span><span><b>${age(t.age_minutes)}</b></span>
      <span>1h <b class="${cls((t.price_change || {}).h1)}">${pct((t.price_change || {}).h1)}</b></span>
    </div>
    ${reason ? `<p class="reason">${esc(reason)}</p>` : ''}
    ${t.news ? `<p class="newsbadge">📰 In den News: <b>${esc(t.news.label)}</b>${t.news.fresh ? ' 🔥' : ''}</p>` : ''}
    ${t.smart_money ? `<p class="newsbadge">🐋 Smart Money kauft: <b>${esc(t.smart_money.wallets)} Wallet${t.smart_money.wallets === 1 ? '' : 's'}</b></p>` : ''}
    ${t.signal_note ? `<p class="note">→ ${esc(t.signal_note)}</p>` : ''}
  </a>`;
}

function topicFacts(tp) {
  const bits = [];
  if (tp.headlines) bits.push(`${tp.headlines} Schlagzeilen`);
  if ((tp.sources || []).length > 1) bits.push(`${tp.sources.length} Quellen`);
  if (tp.fresh) bits.push(`Suche ${String(tp.spike).replace('.', ',')}× über Wochenschnitt`);
  if (tp.wiki) bits.push('Wikipedia-Trend');
  if (tp.coingecko) bits.push('CoinGecko-Trend');
  if ((tp.meme_coins || 0) >= 2) bits.push(`${tp.meme_coins} neue Coins mit dem Namen`);
  return bits.join(' · ');
}

// Kauf-Fenster: laut Plan nur bis 60 s nach dem Signal kaufen (so ist der Plan getestet)
function buyWindowS() {
  const plan = (S.data && S.data.stats && S.data.stats.plan) || {};
  return Number(plan.max_entry_delay_seconds || 60);
}

function buyWindowLine(p) {
  if (!p || p.manual || !p.since) return '';
  const until = p.since + buyWindowS();
  if (Date.now() / 1000 > until + 120) return '';
  return `<span class="buywin" data-buy-until="${esc(until)}">${esc(buyWindowText(until))}</span>`;
}

function buyWindowText(until) {
  const left = Math.round(until - Date.now() / 1000);
  return left > 0 ? `🟢 Kauf-Fenster: noch ${left} s` : '⛔ Kauf-Fenster vorbei – laut Plan nicht mehr kaufen';
}

function tickBuyWindows() {
  document.querySelectorAll('[data-buy-until]').forEach((el) => {
    const until = Number(el.dataset.buyUntil);
    el.textContent = buyWindowText(until);
    el.classList.toggle('over', Date.now() / 1000 > until);
  });
}

function positionsBox(positions) {
  const list = positions || [];
  if (!list.length) return '';
  const rows = list.map((p) => {
    const left = p.remaining_s > 0 ? `noch ca. ${Math.ceil(p.remaining_s / 60)} min` : 'jetzt verkaufen';
    return `<a class="pos-row" href="${tokenHref(p)}">
      <div class="name"><b>$${esc(p.symbol)}</b>${p.manual ? ' <span class="mine">dein Kauf</span>' : ''}${buyWindowLine(p)}<small>seit ${esc(String(p.minutes).replace('.', ','))} min · ${esc(left)}${p.target_pct ? ` · Ziel +${esc(p.target_pct)} %` : ''}${p.stop_pct ? ` · Notbremse −${esc(p.stop_pct)} %` : ''}</small></div>
      <div class="chg ${cls(p.gain_pct)}">${p.gain_pct == null ? '–' : pct(p.gain_pct)}</div>
    </a>`;
  }).join('');
  return `<div class="posbox"><div class="posbox-head">⏱️ Laufende Kaufsignale nach Plan</div>${rows}
    <p class="note">Stand seit dem Signal (bei „dein Kauf“ seit deinem Kauf). Der Bot meldet per Push, wann laut Plan verkauft wird.</p></div>`;
}

function newsBox(news) {
  const topics = ((news || {}).topics || []).slice(0, 4);
  if (!topics.length) return '';
  const rows = topics.map((tp) => {
    const coins = (tp.coins || []).slice(0, 4).map((c) => `<a href="${tokenHref(c)}">$${esc(c.symbol)}</a>`).join(' ');
    return `<div class="topic">
      <div class="topic-head"><b>${esc(tp.label)}</b>${tp.fresh ? '<span class="hot">🔥 hochkochend</span>' : ''}<span class="tscore">${esc(tp.score)}</span></div>
      <small>${esc(topicFacts(tp))}</small>
      ${tp.example && tp.example.title ? `<small class="ex">„${esc(tp.example.title)}“</small>` : ''}
      ${coins ? `<div class="tcoins">Coins: ${coins}</div>` : ''}
    </div>`;
  }).join('');
  return `<details class="newsbox" ${S.newsOpen ? 'open' : ''} data-news-toggle>
    <summary>📰 Heiße Themen in den News <small>${topics.map((tp) => esc(tp.label)).join(', ')}</small></summary>
    ${rows}
    <p class="note">Kein Kaufsignal: Coins zu heißen Themen schwanken stärker, im Papiertest gab es dreimal so viele Rugs.</p>
  </details>`;
}

function planText(p) {
  if (!p || !p.stake_eur) return '';
  const parts = [`${p.stake_eur} € Einsatz`];
  if (p.max_entry_delay_seconds) parts.push(`nur innerhalb von ${p.max_entry_delay_seconds} s nach dem Signal kaufen`);
  if (p.take_profit_pct) parts.push(`Ziel +${p.take_profit_pct} %: dort verkaufen, was darüber geht, entscheidest du`);
  if (p.max_hold_minutes) parts.push(`${p.take_profit_pct ? 'spätestens ' : ''}nach ${p.max_hold_minutes} min verkaufen`);
  if (p.stop_loss_pct) parts.push(`Notbremse Stop-Loss −${p.stop_loss_pct} %`);
  return parts.join(' · ');
}

function marketBanner(m) {
  if (!m || !m.text) return '';
  const light = ['rot', 'gelb', 'gruen'].includes(m.light) ? m.light : 'unbekannt';
  return `<div class="market m-${light}">${esc(m.text)}</div>`;
}

function viewSignals() {
  if (!S.data) {
    return S.error ? `<div class="callout err">${esc(S.error)}</div>`
      : '<div class="list"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>';
  }
  const tokens = S.data.tokens || [];
  const min = (FILTERS.find((f) => f[0] === S.filter) || FILTERS[0])[2];
  const shown = tokens.filter((t) => RANK[t.signal] >= min);
  const chips = FILTERS.map(([id, label, m]) => {
    const n = tokens.filter((t) => RANK[t.signal] >= m).length;
    return `<button class="chip ${S.filter === id ? 'on' : ''}" data-filter="${id}">${label}<span class="n">${n}</span></button>`;
  }).join('');
  const stats = S.data.stats || {};
  const empty = S.data.generated_at
    ? `<div class="empty">Gerade keine ${S.filter === 'buy' ? 'Kaufsignale' : 'Tokens in dieser Ansicht'}.<br>Der Radar sucht weiter – neue Signale kommen per Push.</div>`
    : '<div class="empty">Der erste Scan läuft gerade (ca. 1 Minute) …</div>';
  return `
    ${marketBanner(stats.market)}
    ${positionsBox(S.data.positions)}
    ${newsBox(S.data.news)}
    <div class="chips">${chips}</div>
    <div class="list">${shown.map(card).join('') || empty}</div>
    <p class="disclaimer">${esc(stats.candidates || 0)} Kandidaten · ${esc(stats.passed_filter || 0)} nach Vorfilter ·
      ${esc(stats.safety_checked || 0)} sicherheitsgeprüft${stats.chains ? ` · ${esc(stats.chains.join(', '))}` : ''}<br>
      Keine Anlageberatung. Signale bewerten Momentum und Sicherheit – sie sagen keine Kurse voraus.</p>`;
}

function findToken(chain, address) {
  const key = `${chain}:${address}`;
  const live = ((S.data && S.data.tokens) || []).find((t) => t.chain === chain && t.address === address);
  return live || S.tokenCache[key] || null;
}

async function fetchToken(chain, address, { force = false } = {}) {
  const key = `${chain}:${address}`;
  if (S.tokenLoading[key]) return;
  if (!force && S.tokenCache[key]) return;
  S.tokenLoading[key] = true;
  render();
  try {
    const res = await api(`/api/token?chain=${encodeURIComponent(chain)}&address=${encodeURIComponent(address)}`);
    S.tokenCache[key] = res.token;
    if (S.data && S.data.tokens) {
      const i = S.data.tokens.findIndex((t) => t.chain === chain && t.address === address);
      if (i >= 0) S.data.tokens[i] = res.token;
    }
    if (force) toast('Neu geprüft ✓');
  } catch (e) {
    if (!handleError(e)) toast(e.message);
  } finally {
    S.tokenLoading[key] = false;
    render();
  }
}

function detail(t, { refreshable = true } = {}) {
  const pc = t.price_change || {};
  const flags = (t.safety_flags || []).slice().sort((a, b) => (LEVEL_ORDER[a.level] ?? 9) - (LEVEL_ORDER[b.level] ?? 9));
  const d = t.safety_details || {};
  const links = [['DexScreener', t.url], ...Object.entries(t.safety_links || {})]
    .map(([k, u]) => [k, safeUrl(u)]).filter(([, u]) => u);
  for (const w of t.websites || []) links.push(['Website', safeUrl(w)]);
  for (const s of t.socials || []) links.push([s.type === 'twitter' ? 'X / Twitter' : (s.type || 'Link'), safeUrl(s.url)]);
  const loading = S.tokenLoading[`${t.chain}:${t.address}`];
  return `
  <div class="hero s-${esc(t.signal)}">
    <div class="row">
      ${avatar(t)}
      <div class="name"><b>$${esc(t.symbol)}</b><small>${esc(t.name)} · ${esc(t.chain_label)} · ${esc(t.dex)}</small></div>
    </div>
    <div style="margin-top:12px"><span class="badge s-${esc(t.signal)}">${esc(LABEL[t.signal] || t.signal)}</span></div>
    ${t.signal_note ? `<p class="note">→ ${esc(t.signal_note)}</p>` : ''}
    <div class="scores four">
      ${score('Chance', t.chance)}${score('Momentum', t.momentum)}${score('Sicherheit', t.safety)}${score('Aufmerksamkeit', t.attention)}
    </div>
    ${buyWindowLine(((S.data && S.data.positions) || []).find((p) => p.chain === t.chain && p.address === t.address && !p.manual))}
    <div class="addr"><code>${esc(t.address)}</code></div>
    <div class="inline" style="margin-top:8px">
      <button class="btn green block" data-copy="${esc(t.address)}">Adresse kopieren</button>
      ${refreshable ? `<button class="btn secondary" data-recheck="${esc(t.chain)}|${esc(t.address)}" ${loading ? 'disabled' : ''}>${loading ? 'Prüfe …' : 'Neu prüfen'}</button>` : ''}
    </div>
    <p class="note">Kopieren, in Fomo die Suche öffnen und einfügen. Prüfe dort, dass Name, Chain und Market Cap übereinstimmen.</p>
    ${journalButtons(t)}
  </div>
  ${(t.signal === 'BUY' || t.signal === 'STRONG_BUY') && S.data && S.data.stats && S.data.stats.plan
    ? `<div class="callout info"><b>🎯 Handelsplan</b><br>${esc(planText(S.data.stats.plan))}</div>` : ''}

  ${t.risk && t.risk.rug_rate ? `<h3 class="section-title">Rug-Risiko</h3>
    <div class="panel"><p><span class="risk r-${esc(t.risk.level)}">${esc(t.risk.level)}</span> ${esc((t.risk.reasons || []).join(' · '))}</p>
    <p class="note">Im Papiertest wurde bei „${esc(t.risk.level)}“ in ${esc(t.risk.rug_rate)} der Fälle binnen 30 Minuten ausgeräumt (hoch 11,6 % · mittel 3,8 % · niedrig 0 %). Das sagt etwas über das Risiko, nicht über den Gewinn.</p></div>` : ''}

  ${(t.checklist || []).length ? `<h3 class="section-title">Signal-Check</h3>
    <div class="panel"><ul class="items">${t.checklist.map((c) => `<li class="${c.ok ? 'ok' : 'no'}">${esc(c.label)}: <b>${esc(c.value)}</b> <small>(nötig ${esc(c.need)})</small></li>`).join('')}</ul></div>` : ''}

  <div class="grid3">
    <div class="tile"><span>Preis</span><b>${price(t.price_usd)}</b></div>
    <div class="tile"><span>Market Cap</span><b>${usd(t.market_cap)}</b></div>
    <div class="tile"><span>Liquidität</span><b>${usd(t.liquidity_usd)}</b></div>
    <div class="tile"><span>Alter</span><b>${age(t.age_minutes)}</b></div>
    <div class="tile"><span>Holder</span><b>${esc(count(t.holders || d.holders))}</b></div>
    <div class="tile"><span>Käufer 1h</span><b>${esc(count((t.attention_facts || {}).buyers_h1))}</b></div>
    <div class="tile"><span>Volumen 1h</span><b>${usd((t.volume || {}).h1)}</b></div>
    <div class="tile"><span>Volumen 24h</span><b>${usd((t.volume || {}).h24)}</b></div>
    <div class="tile"><span>Käufe-Anteil 1h</span><b>${buyRatio(t)}</b></div>
  </div>
  <div class="grid4">
    ${['m5', 'h1', 'h6', 'h24'].map((tf) => `<div class="tile"><span>${tf}</span><b class="${cls(pc[tf])}">${pct(pc[tf])}</b></div>`).join('')}
  </div>

  ${t.smart_money ? `<h3 class="section-title">🐋 Smart Money</h3>
    <div class="panel"><p><b>${esc(t.smart_money.wallets)} Wallet${t.smart_money.wallets === 1 ? '' : 's'}</b> mit guter Trefferquote (bis ${esc(Math.round(t.smart_money.best_win_rate * 100))} %) ${t.smart_money.wallets === 1 ? 'hat' : 'haben'} in den letzten 10 Minuten gekauft (zusammen ${usd(t.smart_money.usd)}).</p>
    <p class="note">Der Wallet-Radar lernt mit jedem Tag, welche Wallets früh in später steigende Coins einsteigen. Noch nicht bewiesen, dass das hilft – nur ein zusätzlicher Hinweis.</p></div>` : ''}
  ${t.news ? `<h3 class="section-title">📰 In den News</h3>
    <div class="panel"><p><b>${esc(t.news.label)}</b>${t.news.fresh ? ' 🔥 hochkochend' : ''} · ${esc(t.news.headlines)} Schlagzeilen${(t.news.sources || []).length ? ` (${esc(t.news.sources.join(', '))})` : ''}${(t.news.meme_coins || 0) >= 2 ? ` · ${esc(t.news.meme_coins)} neue Coins mit dem Namen` : ''}</p>
    ${t.news.example && t.news.example.title ? `<p>${safeUrl(t.news.example.link) ? `<a href="${esc(safeUrl(t.news.example.link))}" target="_blank" rel="noopener noreferrer">„${esc(t.news.example.title)}“</a>` : `„${esc(t.news.example.title)}“`} <small>${esc(t.news.example.source || '')}</small></p>` : ''}
    <p class="note">Der Name passt zu einem Thema, das gerade viel Aufmerksamkeit bekommt. Kein Kaufsignal: Im Papiertest schwankten solche Coins stärker (Ø Hoch in 10 min +11,8 % statt +7,9 %), wurden aber dreimal so oft ausgeräumt (7,1 % statt 2,3 %) und lagen im Schnitt nicht besser.</p></div>` : ''}
  ${(t.reasons || []).length ? `<h3 class="section-title">Was dafür spricht</h3>
    <div class="panel"><ul class="items">${t.reasons.map((r) => `<li class="pos">${esc(r)}</li>`).join('')}</ul></div>` : ''}
  ${(t.cautions || []).length ? `<h3 class="section-title">Markt-Warnungen</h3>
    <div class="panel"><ul class="items">${t.cautions.map((r) => `<li class="neg">${esc(r)}</li>`).join('')}</ul></div>` : ''}
  <h3 class="section-title">Sicherheits-Checks${(t.safety_flags || []).length ? '' : ''}</h3>
  <div class="panel">${flags.length
    ? `<ul class="items">${flags.map((f) => `<li class="${esc(f.level)}">${esc(f.text)}${f.penalty ? ` <small>(−${esc(f.penalty)})</small>` : ''}</li>`).join('')}</ul>`
    : '<p>Nicht tief geprüft (Momentum zu schwach). Tippe auf „Neu prüfen“.</p>'}
    ${(t.safety_errors || []).length ? `<p class="note">Nicht erreichbar: ${esc(t.safety_errors.length)} Quelle(n)</p>` : ''}
  </div>
  ${links.length ? `<h3 class="section-title">Links</h3><div class="links">${links.map(([k, u]) =>
    `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(k)}</a>`).join('')}</div>` : ''}
  <p class="disclaimer">Keine Anlageberatung. Nur einsetzen, was du verlieren kannst, und vorher einen Exit-Plan festlegen.</p>`;
}

function viewToken(chain, address) {
  const t = findToken(chain, address);
  if (!t) {
    if (!S.tokenLoading[`${chain}:${address}`]) setTimeout(() => fetchToken(chain, address), 0);
    $('#title').textContent = 'Token';
    return '<div class="list"><div class="skeleton"></div><div class="skeleton"></div></div>';
  }
  $('#title').textContent = `$${t.symbol}`;
  return detail(t);
}

function viewCheck() {
  const c = S.check;
  const chains = [['', 'Automatisch'], ['solana', 'Solana'], ['base', 'Base'], ['bsc', 'BNB Chain'], ['monad', 'Monad'],
    ['ethereum', 'Ethereum']];
  return `
  <div class="panel">
    <div class="field">
      <label for="check-addr">Contract-Adresse (z. B. aus Fomo kopiert)</label>
      <div class="inline">
        <input class="input mono" id="check-addr" autocomplete="off" autocapitalize="off" spellcheck="false"
          placeholder="Adresse einfügen" value="${esc(c.address)}">
        <button class="btn secondary" data-action="paste">Einfügen</button>
      </div>
    </div>
    <div class="field">
      <label for="check-chain">Chain</label>
      <select class="input" id="check-chain">${chains.map(([v, l]) => `<option value="${v}" ${c.chain === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
    </div>
    <p><button class="btn block" data-action="check" ${c.loading ? 'disabled' : ''}>${c.loading ? 'Prüfe … (bis zu 20 s)' : 'Token prüfen'}</button></p>
  </div>
  ${c.error ? `<div class="callout err">${esc(c.error)}</div>` : ''}
  ${c.result ? `<div style="margin-top:14px">${detail(c.result, { refreshable: false })}</div>` : `
  <p class="disclaimer">Prüft Mint/Freeze, Honeypot, Steuern, LP-Lock, Holder-Verteilung, Insider und Momentum – genau wie beim automatischen Scan.</p>`}`;
}

async function runCheck() {
  const address = ($('#check-addr').value || '').trim();
  const chain = $('#check-chain').value;
  S.check = { address, chain, loading: true, result: null, error: null };
  if (!/^[A-Za-z0-9]{20,64}$/.test(address)) {
    S.check.loading = false;
    S.check.error = 'Das sieht nicht wie eine Contract-Adresse aus.';
    render();
    return;
  }
  render();
  try {
    const res = await api(`/api/token?address=${encodeURIComponent(address)}${chain ? `&chain=${chain}` : ''}`);
    S.check.result = res.token;
    S.tokenCache[`${res.token.chain}:${res.token.address}`] = res.token;
  } catch (e) {
    if (!handleError(e)) S.check.error = e.message;
  } finally {
    S.check.loading = false;
    if (route().name === 'pruefen') render();
  }
}

function num(n) {
  return Number(n || 0).toLocaleString('de-DE');
}

function learningBox(l) {
  if (!l) return '';
  const w = l.wallets || {};
  const done = Math.min(l.plan_trades || 0, l.proof_trades || 370);
  const share = Math.round(done / (l.proof_trades || 370) * 100);
  return `<h3 class="section-title">🧠 Was der Bot lernt</h3>
  <div class="panel">
    <p><b>Nachweis:</b> ${esc(done)} von ${esc(l.proof_trades)} Kaufsignalen nach Plan bewertet (${esc(share)} %)${l.plan_avg_net != null ? `, bisher Ø netto <span class="${cls(l.plan_avg_net)}">${pct(l.plan_avg_net)}</span>` : ''}${l.plan_ci ? ` (95 %: ${pct(l.plan_ci[0])} bis ${pct(l.plan_ci[1])})` : ''}${l.plan_verdict ? ` → <b class="${l.plan_verdict === 'Vorteil nachgewiesen' ? 'up' : l.plan_verdict === 'im Minus' ? 'down' : ''}">${esc(l.plan_verdict)}</b>` : ''}</p>
    <div class="meter ${share >= 100 ? 'hi' : share >= 30 ? 'mid' : 'lo'}" style="margin:-4px 0 10px"><i style="width:${Math.max(2, share)}%"></i></div>
    ${l.wallets ? `<p><b>Wallet-Radar:</b> ${num(w.wallets)} Wallets gesehen · ${num(w.rated)} bewertet · ${num(w.smart)} Smart Money · ${num(w.pending)} warten auf Bewertung</p>` : ''}
    <p><b>Lerndaten:</b> ${esc(l.learning_days)} Tag${l.learning_days === 1 ? '' : 'e'} gesammelt${l.learning_rows ? ` (ca. ${num(l.learning_rows)} Messpunkte)` : ''}</p>
    ${l.news_topics != null ? `<p><b>News-Radar:</b> ${esc(l.news_topics)} Themen im Blick</p>` : ''}
    ${historyLines(l.history)}
    ${l.plan_verdict !== 'Vorteil nachgewiesen' ? `<p class="note"><b>Bis zum Nachweis höchstens 5 € pro Trade</b> oder nur beobachten: In einer Simulation von 370 Trades wäre das 100-€-Budget bei 15 € Einsatz und einem Vorteil von −3 % je Trade in 91 % der Fälle vorher aufgebraucht, bei 5 € in 9 %.</p>` : ''}
    <p class="note">Ein Vorteil von +3 % je Trade lässt sich erst nach rund ${esc(l.proof_trades)} bewerteten Signalen sicher erkennen – vorher sagt die Bilanz wenig.</p>
  </div>`;
}

// Verlauf des abendlichen Lern-Checks (Lernprotokoll): je Tag Trades und Ø netto der Regeln der letzten 14 Tage
function historyLines(history) {
  const h = (history || []).slice(-7);
  if (!h.length) return '';
  const day = (d) => `${d.slice(8, 10)}.${d.slice(5, 7)}.`;
  const rule = (r) => `${esc(r.name)} ${num(r.n)} Trades${r.avg_pct == null ? '' : `, <span class="${cls(r.avg_pct)}">${pct(r.avg_pct)}</span>`}`;
  const rows = h.map((e) => `<li><b>${esc(day(e.date))}</b> ${(e.rules || []).map(rule).join(' · ') || 'noch kein Regel-Check'}${e.proof ? ` · Nachweis ${num(e.proof.n)}` : ''}</li>`).join('');
  return `<p><b>Verlauf des Lern-Checks</b> (je Abend, letzte 14 Tage, wie die Pushs):</p><ul class="hist">${rows}</ul>`;
}

// ---------------------------------------------------------------------------
// Trade-Tagebuch: deine echten Käufe und Verkäufe
// ---------------------------------------------------------------------------
function secs(s) {
  if (s == null) return '–';
  const v = Math.round(s);
  return v < 120 ? `${v} s` : `${Math.round(v / 60)} min`;
}

function openTrade(t) {
  const j = S.journal;
  if (!j) return null;
  return (j.open || []).find((x) => x.chain === t.chain && x.address === t.address) || null;
}

function journalButtons(t) {
  if (!t || !t.address) return '';
  if (!S.journal && Date.now() - S.journalAt > 30000 && !S.journalBusy) setTimeout(loadJournal, 0);
  const o = openTrade(t);
  const data = `data-chain="${esc(t.chain)}" data-address="${esc(t.address)}" data-symbol="${esc(t.symbol)}"`;
  if (o) {
    const mins = Math.max(0, Math.round((Date.now() / 1000 - o.buy_ts) / 60));
    const now = o.gain_now != null ? ` · jetzt <span class="${cls(o.gain_now * 100)}">${pct(o.gain_now * 100)}</span>` : '';
    return `<div class="journal-row">
      <span>📓 Gekauft vor ${esc(mins)} min${o.delay_s != null ? ` (${esc(secs(o.delay_s))} nach der Push)` : ''}${now}</span>
      <button class="btn danger" data-action="j-sell" ${data} ${S.journalBusy ? 'disabled' : ''}>💰 Verkauft</button>
    </div>`;
  }
  return `<button class="btn secondary block" style="margin-top:8px" data-action="j-buy" ${data} ${S.journalBusy ? 'disabled' : ''}>✅ Gekauft – ins Tagebuch</button>
    <p class="note">Tippe direkt nach dem Kauf in Fomo. Dann kommen die Ausstiegsmeldungen ab deinem Kaufkurs, und der Bot misst, was bei dir wirklich ankommt.</p>`;
}

async function loadJournal() {
  S.journalBusy = true;
  try {
    S.journal = await api('/api/journal');
  } catch (e) {
    // Älterer Server ohne Tagebuch: still bleiben statt alle 30 s eine Meldung zu zeigen
    if (!handleError(e) && !/Unbekannter Endpunkt/.test(e.message)) toast(e.message);
  } finally {
    S.journalAt = Date.now();
    S.journalBusy = false;
    const r = route().name;
    if (r === 'bilanz' || r === 'token') render();
  }
}

async function journalAction(kind, el) {
  const body = { chain: el.dataset.chain, address: el.dataset.address, symbol: el.dataset.symbol };
  if (kind === 'buy') {
    const stake = prompt('Einsatz in € (wie in Fomo gekauft)', '15');
    if (stake === null) return;
    body.eur = stake.replace(/[^0-9.,]/g, '');
  } else if (kind === 'sell') {
    const got = prompt('Erlös in € laut Fomo (leer lassen = aus dem Kurs schätzen)', '');
    if (got === null) return;
    body.eur = got.replace(/[^0-9.,]/g, '');
  }
  S.journalBusy = true;
  render();
  try {
    if (kind === 'undo') await api('/api/journal/undo', { method: 'POST', body: { id: el.dataset.id } });
    else await api(`/api/journal/${kind}`, { method: 'POST', body });
    toast(kind === 'buy' ? 'Kauf eingetragen – Ausstiegsmeldungen ab deinem Kauf'
      : kind === 'sell' ? 'Verkauf eingetragen' : 'Zurückgenommen');
  } catch (e) {
    if (!handleError(e)) toast(e.message);
  } finally {
    S.journalBusy = false;
  }
  await loadJournal();
}

function journalBox(j) {
  if (!j || !j.trades || !j.trades.length) {
    return `<h3 class="section-title">📓 Dein Tagebuch</h3>
    <div class="panel"><p class="note">Noch keine eigenen Trades. Tippe im Coin-Detail nach dem Kauf in Fomo auf „Gekauft“ und nach dem Verkauf auf „Verkauft“. Dann siehst du hier, wie schnell du nach der Push kaufst und was nach Gebühren wirklich übrig bleibt.</p></div>`;
  }
  const plan = j.plan || {};
  const late = j.with_signal ? `${j.late_buys} von ${j.with_signal} später als ${secs(plan.max_entry_delay_s)}` : '–';
  const tiles = `<div class="grid3" style="margin-top:0">
    <div class="tile"><span>Abgeschlossen</span><b>${num(j.closed)}</b></div>
    <div class="tile"><span>Ø netto</span><b class="${cls(j.avg_net == null ? null : j.avg_net * 100)}">${j.avg_net == null ? '–' : pct(j.avg_net * 100)}</b></div>
    <div class="tile"><span>Ergebnis</span><b class="${cls(j.sum_eur)}">${j.sum_eur >= 0 ? '+' : '−'}${Math.abs(j.sum_eur || 0).toFixed(2).replace('.', ',')} €</b></div>
    <div class="tile"><span>Kauf nach Push</span><b>${esc(secs(j.median_delay_s))}</b></div>
    <div class="tile"><span>Haltedauer</span><b>${esc(secs(j.median_hold_s))}</b></div>
    <div class="tile"><span>Im Plus</span><b>${j.closed ? `${num(j.wins)}/${num(j.closed)}` : '–'}</b></div>
  </div>`;
  const EXIT = (r) => (r.sell_ts ? (r.net == null ? 'verkauft · Kurs fehlte' : `${r.exact ? 'Erlös aus Fomo' : 'geschätzt'} · ${secs(r.hold_s)} gehalten`) : 'offen');
  const rows = j.trades.slice(0, 15).map((r, i) => `
    <div class="bil-row">
      <div class="name"><b>$${esc(r.symbol)}</b><small>${esc(new Date(r.buy_ts * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }))} · ${esc(String(r.stake_eur).replace('.', ','))} € · ${esc(EXIT(r))}${r.delay_s != null ? ` · ${esc(secs(r.delay_s))} nach Push` : ''}</small>
      ${i === 0 ? `<button class="linkbtn" data-action="j-undo" data-id="${esc(r.id)}">${r.sell_ts ? 'Verkauf' : 'Kauf'} zurücknehmen</button>` : ''}</div>
      <div class="chg ${cls(r.net == null ? (r.gain_now == null ? null : r.gain_now * 100) : r.net * 100)}">${r.net != null ? pct(r.net * 100) : r.gain_now != null ? pct(r.gain_now * 100) : '–'}</div>
    </div>`).join('');
  const vp = j.vs_plan || {};
  const compare = vp.n ? `<div class="panel"><p><b>Du gegen den Plan</b> (dieselben ${esc(vp.n)} Kaufsignale): du Ø
    <span class="${cls(vp.real_avg * 100)}">${pct(vp.real_avg * 100)}</span>, Plan Ø
    <span class="${cls(vp.plan_avg * 100)}">${pct(vp.plan_avg * 100)}</span> → deine Ausführung
    ${vp.gap >= 0 ? 'bringt' : 'kostet'} <b>${pct(Math.abs(vp.gap) * 100).replace('+', '')}</b> je Trade.</p>
    <p class="note">Liegt das deutlich im Minus, liegt es an Zeitpunkt, Slippage oder Bauchgefühl, nicht an den Signalen.</p></div>` : '';
  return `<h3 class="section-title">📓 Dein Tagebuch</h3>
  ${tiles}
  ${compare}
  <div class="panel">${rows}
    <p class="note">Plan: kaufen bis ${esc(secs(plan.max_entry_delay_s))} nach der Push (${esc(late)}), spätestens nach ${esc(secs(plan.max_hold_s))} verkaufen. „Erlös aus Fomo“ ist exakt, „geschätzt“ rechnet mit den Kursen beim Tippen plus Fomo-Gebühr und Slippage.</p>
  </div>`;
}

function viewBilanz() {
  if (Date.now() - S.bilanzAt > 60000 && !S.bilanzLoading) setTimeout(loadBilanz, 0);
  if (Date.now() - S.journalAt > 30000 && !S.journalBusy) setTimeout(loadJournal, 0);
  const b = S.bilanz;
  if (!b) return `${S.journal ? journalBox(S.journal) : ''}<div class="list"><div class="skeleton"></div></div>`;
  if (!b.rows.length) {
    return `${journalBox(S.journal)}${learningBox(b.learning)}<div class="empty">Noch keine Kaufsignale im Logbuch.<br>Sobald der Radar ein Kaufsignal findet, siehst du hier, wie es sich entwickelt.</div>`;
  }
  const s = b.summary;
  const tiles = s ? `
  <div class="grid3" style="margin-top:0">
    <div class="tile"><span>Signale</span><b>${s.count}</b></div>
    <div class="tile"><span>Im Plus</span><b>${String(s.win_rate).replace('.', ',')} %</b></div>
    <div class="tile"><span>Median</span><b class="${cls(s.median)}">${pct(s.median)}</b></div>
    <div class="tile"><span>Durchschnitt</span><b class="${cls(s.avg)}">${pct(s.avg)}</b></div>
    <div class="tile"><span>≥ +50 %</span><b class="up">${s.big_wins}</b></div>
    <div class="tile"><span>≤ −50 %</span><b class="down">${s.big_losses}</b></div>
  </div>` : '';
  const p = b.plan_summary;
  const planTiles = p ? `
  <h3 class="section-title">Nach Handelsplan (mit Fomo-Gebühr)</h3>
  <div class="grid3" style="margin-top:0">
    <div class="tile"><span>Trades</span><b>${p.count}</b></div>
    <div class="tile"><span>Ø netto</span><b class="${cls(p.avg_net)}">${pct(p.avg_net)}</b></div>
    <div class="tile"><span>Mit ${String(p.stake_eur).replace('.', ',')} € je Trade</span><b class="${cls(p.eur)}">${p.eur >= 0 ? '+' : '−'}${Math.abs(p.eur).toFixed(2).replace('.', ',')} €</b></div>
    <div class="tile"><span>🎯 Ziel</span><b class="up">${p.targets}</b></div>
    <div class="tile"><span>🛑 Notbremse</span><b class="down">${p.stops}</b></div>
    <div class="tile"><span>🚨 Rug / ⏱️ Zeit</span><b>${p.rugs} / ${p.timeouts}</b></div>
  </div>
  ${p.avg_without_fee != null ? `<p class="note">Ohne Fomo-Gebühr (${pct(p.fomo_fee_pct).replace('+', '')} je Trade für Kauf und Verkauf) wären es Ø <b class="${cls(p.avg_without_fee)}">${pct(p.avg_without_fee)}</b> je Trade. Pool-Gebühr der Börse und Slippage sind darin weiter abgezogen.</p>` : ''}` : '';
  const PLAN = { ziel: '🎯 Ziel', notbremse: '🛑 Notbremse', zeit: '⏱️ Zeit um', rug: '🚨 Rug' };
  const planLine = (pl) => {
    if (!pl) return '';
    if (pl.exit === 'laeuft') return '<small class="plan">Plan: läuft noch</small>';
    if (pl.net_pct == null) return '<small class="plan">Plan: keine Kurse</small>';
    return `<small class="plan">Plan: ${PLAN[pl.exit] || esc(pl.exit)} · <span class="${cls(pl.net_pct)}">${pct(pl.net_pct)}</span></small>`;
  };
  const rows = b.rows.map((r) => `
    <a class="bil-row" href="${tokenHref(r, 'b')}">
      <div class="name"><b>$${esc(r.symbol)}</b><small>${esc(r.time.slice(5, 16))} · ${esc(r.chain_label)} · ${esc(SHORT[r.signal] || r.signal)}</small>${planLine(r.plan)}</div>
      <div class="chg ${cls(r.change_pct)}">${r.change_pct == null ? '–' : pct(r.change_pct)}</div>
    </a>`).join('');
  return `${journalBox(S.journal)}${planTiles}${p ? '<h3 class="section-title">Seit dem Signal</h3>' : ''}${tiles}
    <h3 class="section-title">Signale</h3>
    <div class="panel">${rows}</div>
    ${learningBox(b.learning)}
    <p class="disclaimer">„Nach Handelsplan“: Kauf 60 s nach dem Signal, dann Ziel, Notbremse oder Zeit wie im Plan,
    aus Minutenkursen, mit Fomo-Gebühr, Pool-Gebühr der Börse und Slippage. „Seit dem Signal“: Preis beim Signal vs. jetzt, ohne Gebühren.<br>
    Vertraue den Signalen erst, wenn sie sich über Wochen bewährt haben.</p>`;
}

async function loadBilanz() {
  S.bilanzLoading = true;
  try {
    S.bilanz = await api('/api/bilanz');
    S.bilanzAt = Date.now();
  } catch (e) {
    if (!handleError(e)) toast(e.message);
  } finally {
    S.bilanzLoading = false;
    if (route().name === 'bilanz') render();
  }
}

// ---------------------------------------------------------------------------
// Auto-Trader (Papier)
// ---------------------------------------------------------------------------
const SRC_NAMES = {
  fomo: 'Fomo-Trader', 'fomo-konsens': 'Fomo-Konsens (2+ Fomo-Trader)', 'fomo-neu': 'Fomo-Ranglisten (neu)',
  konsens3: 'Konsens (3+ Wallets)', konsens: 'Konsens (2+ Wallets)', 'frueh-konsens': 'Frühkäufer-Konsens',
  vorauswahl: 'Vorauswahl-Wallets', bot: 'Bot-Kaufsignale', 'alle-kol': 'Jeder Wallet-Kauf (Vergleich)',
  'fomo-roh': 'Fomo ohne Mindestkauf (Test)',
};
const srcName = (s) => SRC_NAMES[s] || s;
function eur(x) {
  if (x == null) return '–';
  return `${x > 0 ? '+' : ''}${x.toFixed(2).replace('.', ',')} €`;
}
function hhmm(ts) {
  return ts ? new Date(ts * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '–';
}

async function loadAuto() {
  try { S.auto = await api('/api/autotrader'); } catch (e) { if (!handleError(e)) S.auto = { error: e.message }; }
  if (route().name === 'auto') render();
}

function viewAuto() {
  if (!S.auto) { setTimeout(loadAuto, 0); return '<div class="empty">Lade den Auto-Trader …</div>'; }
  const a = S.auto;
  if (a.error) return `<div class="callout warn">${esc(a.error)}</div>`;
  if (!a.enabled) {
    return `<div class="callout info">Der Auto-Trader ist aus. Er startet mit dem Server, wenn in <code>config.json</code> unter
      <code>"autotrader"</code> der Wert <code>"enabled": true</code> steht (Standard). Danach den Server neu starten.</div>`;
  }
  const pol = store.get('autoPol', 'nachziehen');
  const P = a.policies[pol] || { total: { n: 0 }, sources: [] };
  const T = P.total;
  const D = (a.day || {})[pol] || { n: 0 };
  const run = a.running || {};
  const dot = (on) => `<span class="badge ${on ? 's-BUY' : 's-AVOID'}">${on ? 'läuft' : 'aus'}</span>`;
  const groups = Object.entries((a.wallets || {}).groups || {}).map(([g, n]) => `${esc(g)} ${n}`).join(' · ');
  const rows = P.sources.map((r) => `
    <div class="setting"><div><b>${esc(srcName(r.src))}</b><small>${r.n} Trades · ${r.wins} im Plus</small></div>
      <div class="right"><b class="${cls(r.sum_eur)}">${esc(eur(r.sum_eur))}</b><small class="${cls(r.avg)}">Ø ${esc(pct(r.avg))}</small></div></div>`).join('');
  const open = (a.open || []).map((o) => `
    <div class="setting"><div><b>$${esc(o.name || (o.mint || '').slice(0, 6))}</b><small>${esc(srcName(o.src))} · seit ${esc(ago(o.entry_ts).replace('vor ', ''))}</small></div>
      <a class="btn secondary" href="#/token/solana/${encodeURIComponent(o.mint)}">Ansehen</a></div>`).join('');
  const recent = (a.recent || []).map((t) => `
    <div class="setting"><div><b>$${esc(t.name || t.mint.slice(0, 6))}</b><small>${esc(hhmm(t.entry_ts))} · ${esc(srcName(t.src))}${t.peak != null ? ` · Hoch ${esc(pct(t.peak * 100))}` : ''}</small></div>
      <b class="${cls(t[pol])}">${esc(pct(t[pol]))}</b></div>`).join('');
  return `
    <div class="callout info">Papiermodus: Der Auto-Trader kauft nichts echt. Er rechnet jeden erkannten Kauf der beobachteten
      Wallets mit echten Jupiter-Kursen und ${esc(String(a.stake_eur).replace('.', ','))} € Einsatz nach. Er läuft nur, solange dein Laptop an ist.</div>
    <div class="seg wide"><button data-autopol="nachziehen" class="${pol === 'nachziehen' ? 'on' : ''}">Hauptregel „nachziehen“</button><button data-autopol="schwung" class="${pol === 'schwung' ? 'on' : ''}">„schwung“</button></div>
    <div class="grid4">
      <div class="tile"><span>Trades</span><b>${T.n}</b></div>
      <div class="tile"><span>Ø je Trade</span><b class="${cls(T.avg)}">${esc(pct(T.avg))}</b></div>
      <div class="tile"><span>Summe</span><b class="${cls(T.sum_eur)}">${esc(Math.abs(T.sum_eur || 0) >= 100
        ? `${T.sum_eur > 0 ? '+' : ''}${Math.round(T.sum_eur)} €` : eur(T.sum_eur))}</b></div>
      <div class="tile"><span>Im Plus</span><b>${T.n ? Math.round((T.wins / T.n) * 100) : 0} %</b></div>
    </div>
    <p class="note">Jeder Coin einmal (in 2 h). Letzte 24 h: ${D.n} Trades, ${esc(eur(D.sum_eur))}. Seit ${esc(hhmm(a.since))}.</p>
    <h3 class="section-title">Nach Quelle</h3>
    <div class="panel">${rows || '<p class="note">Noch keine abgeschlossenen Trades. Der erste Kauf kommt, sobald eine beobachtete Wallet kauft.</p>'}</div>
    <h3 class="section-title">Offen (${(a.open || []).length})</h3>
    <div class="panel">${open || '<p class="note">Gerade keine offene Position.</p>'}</div>
    <h3 class="section-title">Letzte Trades</h3>
    <div class="panel">${recent || '<p class="note">Noch keine.</p>'}</div>
    <h3 class="section-title">Status</h3>
    <div class="panel">
      <div class="setting"><div><b>Wallet-Beobachtung</b><small>${(a.wallets || {}).total || 0} Wallets · ${groups}</small></div>${dot(run.kol)}</div>
      <div class="setting"><div><b>Auto-Trader</b><small>${a.started ? `gestartet ${esc(ago(a.started))}` : '–'}${a.restarts ? ` · ${a.restarts}× neu gestartet` : ''}</small></div>${dot(run.auto)}</div>
    </div>
    <div class="callout warn">Keine Anlageberatung. Bisher ist keine Quelle als dauerhaft profitabel bewiesen; die Prüfung nach
      den vorab festgelegten Regeln kommt am 16. und 23.12.</div>`;
}

// ---------------------------------------------------------------------------
// Push-Benachrichtigungen
// ---------------------------------------------------------------------------
function b64ToBytes(b64) {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

async function readPushState() {
  const secure = window.isSecureContext;
  if (!secure) return { supported: false, reason: 'Push braucht eine HTTPS-Adresse (siehe README: „iPhone-App“).' };
  if (!('serviceWorker' in navigator)) return { supported: false, reason: 'Dieser Browser unterstützt keine Service Worker.' };
  if (!('PushManager' in window) || !('Notification' in window)) {
    return {
      supported: false,
      reason: isIOS() && !isStandalone()
        ? 'Auf dem iPhone funktioniert Push nur in der installierten App: erst zum Home-Bildschirm hinzufügen (siehe unten), dann die App von dort öffnen.'
        : 'Dieser Browser unterstützt kein Web Push (iPhone: iOS 16.4 oder neuer nötig).',
    };
  }
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  let server = null;
  if (sub) {
    try { server = await api('/api/push/status', { method: 'POST', body: { endpoint: sub.endpoint } }); } catch (e) { server = null; }
  }
  return { supported: true, permission: Notification.permission, sub, subscribed: !!(sub && server && server.subscribed),
    minSignal: (server && server.minSignal) || store.get('minSignal', 'BUY'),
    keyOk: !server || server.keyOk !== false, last: (server && server.last) || null };
}

// Hält die Anmeldung aktuell, ohne dass man etwas tippen muss: Kennt der Server dieses Gerät nicht mehr (z. B. nach
// einer Neuinstallation) oder passt der Server-Schlüssel nicht mehr, meldet die App das Gerät neu an.
async function syncPush() {
  try {
    if (!window.isSecureContext || !('serviceWorker' in navigator) || !('PushManager' in window)
      || !('Notification' in window) || Notification.permission !== 'granted') return;
    const info = S.push.key || (S.push.key = await api('/api/push/key'));
    if (!info.available) return;
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    let server = sub ? await api('/api/push/status', { method: 'POST', body: { endpoint: sub.endpoint } }) : null;
    if (sub && server && server.subscribed && server.keyOk !== false) return;
    if (!sub && !store.get('pushWanted', false)) return;
    if (sub && server && server.keyOk === false) { await sub.unsubscribe(); sub = null; }
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(info.publicKey) });
    await api('/api/push/subscribe', { method: 'POST',
      body: { subscription: sub.toJSON(), minSignal: store.get('minSignal', 'BUY') } });
    store.set('pushWanted', true);
  } catch (e) { /* still: Einstellungen zeigen den Zustand, dort lässt sich Push neu aktivieren */ }
}

async function refreshPush() {
  try {
    if (!S.push.key) S.push.key = await api('/api/push/key');
    S.push.state = await readPushState();
  } catch (e) {
    if (!handleError(e)) S.push.state = { supported: false, reason: e.message };
  }
  if (route().name === 'einstellungen') render();
}

async function enablePush() {
  // Wichtig für iOS: die Erlaubnis direkt im Tipp-Ereignis anfragen, vor allem anderen.
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    toast('Benachrichtigungen sind nicht erlaubt – in den iPhone-Einstellungen unter „Mitteilungen“ freigeben.');
    return refreshPush();
  }
  S.push.busy = true;
  render();
  try {
    const info = S.push.key || (S.push.key = await api('/api/push/key'));
    if (!info.available) throw new Error(info.reason || 'Push ist auf dem Server nicht verfügbar');
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    const appKey = b64ToBytes(info.publicKey);
    if (sub) {
      const current = sub.options && sub.options.applicationServerKey
        ? new Uint8Array(sub.options.applicationServerKey) : null;
      let stale = current && current.join() !== appKey.join();
      if (!stale && !current) {  // Safari liefert den Schlüssel nicht immer mit: dann fragt die App den Server
        const server = await api('/api/push/status', { method: 'POST', body: { endpoint: sub.endpoint } }).catch(() => null);
        stale = !!(server && server.keyOk === false);
      }
      if (stale) { await sub.unsubscribe(); sub = null; }
    }
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: appKey });
    await api('/api/push/subscribe', { method: 'POST',
      body: { subscription: sub.toJSON(), minSignal: store.get('minSignal', 'BUY') } });
    store.set('pushWanted', true);
    toast('Push ist aktiv ✓ – tippe auf „Test-Push“');
  } catch (e) {
    if (!handleError(e)) toast(`Push konnte nicht aktiviert werden: ${e.message}`);
  } finally {
    S.push.busy = false;
    await refreshPush();
  }
}

async function disablePush() {
  S.push.busy = true;
  render();
  try {
    const reg = await navigator.serviceWorker.ready;
    const sub = await reg.pushManager.getSubscription();
    if (sub) {
      await api('/api/push/unsubscribe', { method: 'POST', body: { endpoint: sub.endpoint } }).catch(() => {});
      await sub.unsubscribe();
    }
    store.set('pushWanted', false);
    toast('Push ausgeschaltet');
  } finally {
    S.push.busy = false;
    await refreshPush();
  }
}

async function setMinSignal(value) {
  store.set('minSignal', value);
  const st = S.push.state;
  if (st && st.subscribed && st.sub) {
    try {
      await api('/api/push/subscribe', { method: 'POST', body: { subscription: st.sub.toJSON(), minSignal: value } });
      toast(value === 'STRONG_BUY' ? 'Nur noch starke Kaufsignale' : 'Alle Kaufsignale');
    } catch (e) { if (!handleError(e)) toast(e.message); }
  }
  await refreshPush();
}

async function testPush() {
  const st = S.push.state;
  if (!st || !st.sub) return;
  try {
    await api('/api/push/test', { method: 'POST', body: { endpoint: st.sub.endpoint } });
    toast('Test-Push vom Dienst angenommen – kommt in wenigen Sekunden');
  } catch (e) { if (!handleError(e)) toast(`Test-Push fehlgeschlagen: ${e.message}`); }
  await refreshPush();
}

function lastDelivery(last) {
  if (!last || !last.ts) return '';
  const when = new Date(last.ts * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  const ok = last.status >= 200 && last.status < 300;
  return `<div class="setting"><div><b>Letzte Zustellung</b><small>${ok ? `✓ angenommen am ${esc(when)}`
    : `✗ ${esc(when)}: Fehler ${esc(last.status || 'ohne Antwort')} ${esc(last.error || '')}`}</small></div></div>`;
}

function viewSettings() {
  if (!S.push.state) setTimeout(refreshPush, 0);
  const st = S.push.state;
  const key = store.get('key', '');
  let push;
  if (!st) push = '<p>Prüfe …</p>';
  else if (!st.supported) push = `<p>${esc(st.reason)}</p>`;
  else {
    const min = st.minSignal || 'BUY';
    push = `
      <div class="setting"><div><b>Status</b><small>${st.subscribed ? 'Aktiv – neue Signale kommen als Mitteilung'
        : st.permission === 'denied' ? 'Blockiert – in den iPhone-Einstellungen unter Mitteilungen → Meme Radar erlauben'
          : 'Aus'}</small></div>
        ${st.subscribed
          ? `<button class="btn danger" data-action="push-off" ${S.push.busy ? 'disabled' : ''}>Ausschalten</button>`
          : `<button class="btn green" data-action="push-on" ${S.push.busy || st.permission === 'denied' ? 'disabled' : ''}>${S.push.busy ? '…' : 'Aktivieren'}</button>`}
      </div>
      <div class="setting"><div><b>Melden bei</b><small>Welche Signale eine Mitteilung auslösen</small></div>
        <div class="seg"><button data-min="BUY" class="${min === 'BUY' ? 'on' : ''}">Kaufsignal</button><button data-min="STRONG_BUY" class="${min === 'STRONG_BUY' ? 'on' : ''}">Nur stark</button></div>
      </div>
      ${st.subscribed ? `<div class="setting"><div><b>Test</b><small>Prüft, ob Mitteilungen ankommen</small></div>
        <button class="btn secondary" data-action="push-test">Test-Push</button></div>` : ''}
      ${st.subscribed && !st.keyOk ? '<div class="callout warn">Der Server hat einen neuen Schlüssel. Bitte „Ausschalten“ und dann wieder „Aktivieren“ tippen.</div>' : ''}
      ${st.subscribed ? lastDelivery(st.last) : ''}`;
  }
  const install = isStandalone() ? '' : `
    <h3 class="section-title">Als App installieren</h3>
    <div class="callout info">${isIOS() ? `So kommt Meme Radar auf deinen Home-Bildschirm:
      <ol><li>Unten in Safari auf <b>Teilen</b> tippen (Quadrat mit Pfeil).</li>
      <li><b>„Zum Home-Bildschirm“</b> wählen und „Hinzufügen“ tippen.</li>
      <li>Meme Radar vom Home-Bildschirm öffnen, Schlüssel eingeben, dann hier Push aktivieren.</li></ol>`
      : 'Im Browser-Menü „App installieren“ bzw. „Zum Startbildschirm hinzufügen“ wählen.'}</div>`;
  return `
    ${install}
    <h3 class="section-title">Push-Benachrichtigungen</h3>
    <div class="panel">${push}</div>
    <h3 class="section-title">Verbindung</h3>
    <div class="panel">
      <div class="setting"><div><b>Server</b><small>${esc(location.host)}</small></div><span class="badge s-BUY">verbunden</span></div>
      <div class="setting"><div><b>Zugangsschlüssel</b><small>•••• •••• ${esc(key.slice(-4))}</small></div>
        <button class="btn secondary" data-action="logout">Trennen</button></div>
      <div class="setting"><div><b>Scan-Intervall</b><small>${S.data ? `${esc(S.data.interval)} s · Version ${esc(S.data.version)}` : '–'}</small></div></div>
    </div>
    <h3 class="section-title">Wichtig</h3>
    <div class="callout warn">Keine Anlageberatung. Die Signale messen, was gerade passiert – sie sagen keine Kurse voraus.
      Meme-Coins können jederzeit 90 % und mehr verlieren. Kaufe nur, was du verlieren kannst, und lege vorher fest, wann du verkaufst.</div>`;
}

// ---------------------------------------------------------------------------
// Einrichtung (Zugangsschlüssel)
// ---------------------------------------------------------------------------
function viewSetup() {
  return `
  <div class="setup">
    <img src="/icons/icon-192.png" alt="">
    <h2>Mit deinem Radar verbinden</h2>
    <p>Gib den Zugangsschlüssel ein. Er steht im Terminal, in dem <code>python3 -m memetracker server</code> läuft.</p>
    <div class="field"><input class="input mono setup-key" id="setup-key" placeholder="XXXX-XXXX-XXXX" autocomplete="off"
      autocapitalize="characters" spellcheck="false"></div>
    <button class="btn block" data-action="connect">Verbinden</button>
  </div>`;
}

async function connect() {
  const key = normKey($('#setup-key').value);
  if (key.length < 8) { toast('Bitte den vollständigen Schlüssel eingeben'); return; }
  store.set('key', key);
  S.data = null;
  S.error = null;
  render();
  await loadSignals();
  if (store.get('key')) {
    toast('Verbunden ✓');
    if (!location.hash) location.hash = '#/signale';
  }
}

// ---------------------------------------------------------------------------
// Ereignisse
// ---------------------------------------------------------------------------
let toastTimer = null;
function toast(msg) {
  const el = $('#toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (e) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (err) { /* egal */ }
    ta.remove();
  }
  toast('Adresse kopiert – jetzt in Fomo einfügen');
}

// Aufgeklappte News-Box merken (sonst klappt sie bei jeder Aktualisierung wieder zu)
document.addEventListener('toggle', (e) => {
  if (e.target.matches && e.target.matches('[data-news-toggle]')) S.newsOpen = e.target.open;
}, true);

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-filter],[data-copy],[data-recheck],[data-action],[data-min],[data-autopol]');
  if (!el) return;
  if (el.dataset.autopol) {
    store.set('autoPol', el.dataset.autopol);
    render();
  } else if (el.dataset.filter) {
    S.filter = el.dataset.filter;
    store.set('filter', S.filter);
    render();
  } else if (el.dataset.copy) {
    copy(el.dataset.copy);
  } else if (el.dataset.recheck) {
    const [chain, address] = el.dataset.recheck.split('|');
    fetchToken(chain, address, { force: true });
  } else if (el.dataset.min) {
    setMinSignal(el.dataset.min);
  } else {
    const a = el.dataset.action;
    if (a === 'connect') connect();
    else if (a === 'check') runCheck();
    else if (a === 'paste') {
      navigator.clipboard.readText().then((t) => { $('#check-addr').value = (t || '').trim(); })
        .catch(() => toast('Einfügen nicht erlaubt – lange ins Feld tippen und „Einfügen“ wählen'));
    } else if (a === 'j-buy') journalAction('buy', el);
    else if (a === 'j-sell') journalAction('sell', el);
    else if (a === 'j-undo') journalAction('undo', el);
    else if (a === 'push-on') enablePush();
    else if (a === 'push-off') disablePush();
    else if (a === 'push-test') testPush();
    else if (a === 'logout') {
      store.del('key');
      S.data = null;
      render();
    }
  }
});

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  if (e.target.id === 'setup-key') connect();
  if (e.target.id === 'check-addr') runCheck();
});

// Kaputte Token-Bilder ausblenden (CSP erlaubt keine Inline-Handler)
document.addEventListener('error', (e) => {
  const img = e.target;
  if (img && img.tagName === 'IMG' && img.hasAttribute('data-fallback')) img.remove();
}, true);

$('#refresh').addEventListener('click', () => { loadSignals(); if (route().name === 'auto') loadAuto(); });
$('#back').addEventListener('click', () => {
  const r = route();
  if (history.length > 1) history.back();
  else location.hash = r.args[2] === 'b' ? '#/bilanz' : '#/signale';
});

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') loadSignals({ quiet: true });
});

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
  navigator.serviceWorker.addEventListener('message', (e) => {
    if (e.data && e.data.type === 'open') {
      const url = new URL(e.data.url, location.origin);
      location.hash = url.hash || '#/signale';
      loadSignals({ quiet: true });
    }
  });
}

// Start
render();
loadSignals({ quiet: true });
syncPush();
setInterval(() => {
  if (document.visibilityState !== 'visible') return;
  loadSignals({ quiet: true });
  if (route().name === 'auto') loadAuto();
}, 30000);
setInterval(() => { if (document.visibilityState === 'visible') { updateStatus(); tickBuyWindows(); } }, 1000);
