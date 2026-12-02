#!/usr/bin/env bash
# Richtet Meme Radar als Dauer-Dienst ein – läuft rund um die Uhr, auch wenn dein Laptop aus ist.
# Für Raspberry Pi, Cloud-Server (VPS) oder jeden Linux-Rechner mit systemd (Ubuntu, Debian, Raspberry Pi OS).
#
# Aufruf im Ordner memecoin-tracker (als normaler Benutzer, sudo wird bei Bedarf abgefragt):
#   bash linux-server-einrichten.sh
set -euo pipefail
cd "$(dirname "$0")"
DIR="$(pwd)"
RUN_USER="${SUDO_USER:-$(id -un)}"
PORT="${PORT:-8080}"
SUDO=""
if [ "$(id -u)" -ne 0 ]; then SUDO="sudo"; fi

echo "== 1/4  Systempakete"
if command -v apt-get >/dev/null 2>&1; then
  $SUDO apt-get update -qq
  $SUDO apt-get install -y -qq python3 python3-venv curl
fi

echo "== 2/4  Python-Umgebung"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt

echo "== 3/4  Dienst einrichten (startet nach jedem Neustart, startet nach Abstürzen neu)"
$SUDO tee /etc/systemd/system/meme-radar.service >/dev/null <<UNIT
[Unit]
Description=Meme Radar (Meme-Coin-Scanner + iPhone-App)
After=network-online.target
Wants=network-online.target

[Service]
User=$RUN_USER
WorkingDirectory=$DIR
Environment=PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
ExecStart=$DIR/.venv/bin/python -m memetracker server --port $PORT
Restart=always
RestartSec=15

[Install]
WantedBy=multi-user.target
UNIT
$SUDO systemctl daemon-reload
$SUDO systemctl enable --now meme-radar

echo "== 4/4  HTTPS-Adresse über Tailscale Funnel"
if ! command -v tailscale >/dev/null 2>&1; then
  # Offizielles Installationsskript von Tailscale
  curl -fsSL https://tailscale.com/install.sh | $SUDO sh
fi
$SUDO tailscale up            # zeigt beim ersten Mal einen Anmelde-Link – im Browser öffnen
$SUDO tailscale funnel --bg "$PORT"

for _ in $(seq 1 30); do [ -f .memetracker_server.json ] && break; sleep 1; done
echo
.venv/bin/python -m memetracker link || true
echo
echo "Fertig. Status: systemctl status meme-radar   ·   Live-Log: journalctl -u meme-radar -f"
