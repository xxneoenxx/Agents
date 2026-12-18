"""Kleiner HTTP-Client nur mit der Standardbibliothek: Rate-Limits, Retries, Cache."""
from __future__ import annotations

import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

USER_AGENT = "memecoin-tracker/1.0 (+python-urllib)"

# Anfragen pro Minute je Host (vorsichtig unter den öffentlichen Limits)
HOST_LIMITS = {
    "api.dexscreener.com": 240,
    "api.geckoterminal.com": 25,
    "api.rugcheck.xyz": 60,
    "api.gopluslabs.io": 30,
    "api.honeypot.is": 60,
    "api.telegram.org": 30,
}


class HttpError(Exception):
    """Anfrage endgültig fehlgeschlagen. ``status`` ist der HTTP-Status (z. B. 404) oder None bei Netzfehlern."""

    def __init__(self, message: str, status: Optional[int] = None) -> None:
        super().__init__(message)
        self.status = status


class _RateLimiter:
    def __init__(self, per_minute: int) -> None:
        self.interval = 60.0 / max(1, per_minute)
        self.lock = threading.Lock()
        self.next_slot = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            slot = max(now, self.next_slot)
            self.next_slot = slot + self.interval
        delay = slot - now
        if delay > 0:
            time.sleep(delay)


class HttpClient:
    def __init__(self, timeout: float = 20.0, retries: int = 2) -> None:
        self.timeout = timeout
        self.retries = retries
        self._limiters: Dict[str, _RateLimiter] = {}
        self._cache: Dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()
        self._purged = time.time()

    def _limiter(self, host: str) -> _RateLimiter:
        with self._lock:
            if host not in self._limiters:
                self._limiters[host] = _RateLimiter(HOST_LIMITS.get(host, 60))
            return self._limiters[host]

    def get_json(self, url: str, params: Optional[Dict[str, Any]] = None, ttl: float = 0) -> Any:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        hit = self._cache_get(url, ttl)
        if hit is not None:
            return hit[1]
        data = self._request("GET", url)
        self._cache_put(url, data, ttl)
        return data

    def post_json(self, url: str, payload: Dict[str, Any]) -> Any:
        return self._request("POST", url, payload)

    def get_text(self, url: str, ttl: float = 0) -> str:
        """Rohtext (z. B. RSS-Feeds), mit demselben Rate-Limit und Cache wie get_json."""
        hit = self._cache_get(url, ttl)
        if hit is not None:
            return hit[1]
        data = self._request("GET", url, raw=True) or ""
        self._cache_put(url, data, ttl)
        return data

    # ------------------------------------------------------------------ Cache
    # Abgelaufene Einträge werden regelmäßig entfernt. Ohne das wächst der Cache im Dauerbetrieb mit jeder neuen URL
    # (jede Coin-Kombination bei DexScreener, jeder RugCheck-Bericht, jede Trade-Liste) und der Server läuft über Tage voll.
    CACHE_MAX = 2000
    PURGE_SECONDS = 60

    def _cache_get(self, url: str, ttl: float) -> Optional[Tuple[float, Any]]:
        if ttl <= 0:
            return None
        with self._lock:
            hit = self._cache.get(url)
        return hit if hit and hit[0] > time.time() else None

    def _cache_put(self, url: str, data: Any, ttl: float) -> None:
        if ttl <= 0:
            return
        now = time.time()
        with self._lock:
            self._cache[url] = (now + ttl, data)
            if now - self._purged >= self.PURGE_SECONDS or len(self._cache) > self.CACHE_MAX:
                self._purged = now
                self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
                if len(self._cache) > self.CACHE_MAX:  # Notbremse: die zuerst ablaufenden Einträge verwerfen
                    keep = sorted(self._cache.items(), key=lambda kv: kv[1][0])[-(self.CACHE_MAX // 2):]
                    self._cache = dict(keep)

    def cache_size(self) -> int:
        with self._lock:
            return len(self._cache)

    def _request(self, method: str, url: str, payload: Optional[Dict[str, Any]] = None, raw: bool = False) -> Any:
        host = urllib.parse.urlparse(url).hostname or ""
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"User-Agent": USER_AGENT,
                   "Accept": "application/rss+xml, application/xml, text/xml, */*" if raw else "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"

        last_error: Optional[Exception] = None
        status: Optional[int] = None
        for attempt in range(self.retries + 1):
            self._limiter(host).wait()
            req = urllib.request.Request(url, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    content = resp.read()
                if raw:
                    return content.decode("utf-8", errors="replace")
                return json.loads(content.decode("utf-8")) if content else None
            except urllib.error.HTTPError as exc:
                last_error, status = exc, exc.code
                # 429 / 5xx: kurz warten und erneut versuchen, sonst aufgeben
                if exc.code == 429 or exc.code >= 500:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    wait = float(retry_after) if retry_after and retry_after.isdigit() else 2.0 * (attempt + 1)
                    time.sleep(min(wait, 20))
                    continue
                break
            except (http.client.HTTPException, OSError, ValueError) as exc:
                # Netzfehler, Zeitüberschreitung, mitten in der Antwort abgebrochene Verbindung (IncompleteRead),
                # kaputtes JSON oder UTF-8: erneut versuchen. Vorher rutschte IncompleteRead an allen
                # ``except HttpError`` vorbei und konnte eine ganze Prüfung abbrechen.
                last_error, status = exc, None
                time.sleep(1.0 * (attempt + 1))
        raise HttpError(f"{method} {url} fehlgeschlagen: {last_error}", status=status)
