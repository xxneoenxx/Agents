#!/bin/bash
# Doppelklick (Mac) startet die iPhone-App „Meme Radar“: Server + HTTPS-Adresse (Tailscale) + QR-Code.
# Linux: bash Meme-Radar-starten.command
cd "$(dirname "$0")" || exit 1

PY="$(command -v python3)"
if [ -z "$PY" ]; then
  echo "Python 3 fehlt. Bitte installieren: https://www.python.org/downloads/"
  read -r -p "Enter zum Schließen …"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Erster Start: richte die Python-Umgebung ein (dauert kurz) …"
  if ! "$PY" -m venv .venv; then
    echo "Konnte die Python-Umgebung nicht anlegen."
    read -r -p "Enter zum Schließen …"
    exit 1
  fi
fi

.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt \
  || echo "Hinweis: Zusatzpakete fehlen – Push oder QR-Code sind evtl. nicht verfügbar."

.venv/bin/python -m memetracker server --tailscale "$@"
read -r -p "Server beendet. Enter zum Schließen …"
