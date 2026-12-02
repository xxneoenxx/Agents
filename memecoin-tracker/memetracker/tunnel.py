"""HTTPS-Adresse für die iPhone-App per Tailscale Funnel einrichten + QR-Code im Terminal.

Tailscale Funnel macht den lokalen Server unter einer festen Adresse wie
https://mein-laptop.tail1234.ts.net im Internet erreichbar. Das iPhone braucht dafür kein Tailscale.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Callable, List, Optional

CANDIDATES = [
    "tailscale",
    r"C:\Program Files\Tailscale\tailscale.exe",
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
]


def find_tailscale(candidates: Optional[List[str]] = None) -> Optional[str]:
    for candidate in candidates or CANDIDATES:
        found = shutil.which(candidate)
        if found:
            return found
        if os.path.isabs(candidate) and os.path.isfile(candidate):
            return candidate
    return None


def parse_status(raw: str) -> dict:
    """Wertet `tailscale status --json` aus: Anmeldestatus und eigener DNS-Name."""
    data = json.loads(raw)
    self_node = data.get("Self") or {}
    return {
        "state": data.get("BackendState", ""),
        "dns_name": (self_node.get("DNSName") or "").rstrip("."),
        "auth_url": data.get("AuthURL", ""),
    }


def tailscale_url(exe: Optional[str] = None, run=subprocess.run) -> Optional[str]:
    """Öffentliche Adresse dieses Rechners laut Tailscale (ohne etwas einzuschalten), sonst None."""
    exe = exe or find_tailscale()
    if not exe:
        return None
    try:
        info = parse_status(run([exe, "status", "--json"], capture_output=True, text=True, timeout=20).stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if info["state"] != "Running" or not info["dns_name"]:
        return None
    return f"https://{info['dns_name']}"


def setup_funnel(port: int, say: Callable[[str, bool], None], exe: Optional[str] = None,
                 run=subprocess.run) -> Optional[str]:
    """Startet Tailscale Funnel für ``port`` und gibt die öffentliche HTTPS-Adresse zurück (oder None)."""
    exe = exe or find_tailscale()
    if not exe:
        say("Tailscale ist nicht installiert → https://tailscale.com/download (danach anmelden und neu starten).", True)
        return None
    try:
        status = run([exe, "status", "--json"], capture_output=True, text=True, timeout=20)
        info = parse_status(status.stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        say(f"Tailscale antwortet nicht ({exc}). Läuft die Tailscale-App?", True)
        return None
    if info["state"] != "Running" or not info["dns_name"]:
        hint = f" Anmelden: {info['auth_url']}" if info["auth_url"] else " Öffne die Tailscale-App und melde dich an."
        say(f"Tailscale ist nicht verbunden (Status: {info['state'] or 'unbekannt'}).{hint}", True)
        return None

    say("Richte Tailscale Funnel ein … (beim ersten Mal erscheint evtl. ein Link zum Freischalten – öffnen und bestätigen)",
        False)
    try:
        # Ausgabe nicht abfangen: Freischalt-Links von Tailscale sollen sichtbar sein
        result = run([exe, "funnel", "--bg", str(port)], timeout=600)
    except (OSError, subprocess.SubprocessError) as exc:
        say(f"Tailscale Funnel konnte nicht gestartet werden: {exc}", True)
        return None
    if result.returncode != 0:
        say("Tailscale Funnel ist fehlgeschlagen. Unter Linux ggf. einmal `sudo tailscale set --operator=$USER` "
            "ausführen, sonst die Meldung oben beachten.", True)
        return None
    return f"https://{info['dns_name']}"


def print_qr(url: str) -> bool:
    """QR-Code im Terminal ausgeben (braucht das Paket `qrcode`). Gibt False zurück, wenn nicht möglich."""
    try:
        import qrcode
    except ImportError:
        return False
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    try:
        qr.print_ascii(invert=True)
    except UnicodeEncodeError:
        return False
    return True
