@echo off
rem Doppelklick (Windows) startet die iPhone-App "Meme Radar": Server + HTTPS-Adresse (Tailscale) + QR-Code.
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3 fehlt. Bitte installieren: https://www.python.org/downloads/
  echo Beim Installieren den Haken bei "Add Python to PATH" setzen.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Erster Start: richte die Python-Umgebung ein ^(dauert kurz^) ...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo Konnte die Python-Umgebung nicht anlegen.
    pause
    exit /b 1
  )
)

".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 echo Hinweis: Zusatzpakete fehlen - Push oder QR-Code sind evtl. nicht verfuegbar.

".venv\Scripts\python.exe" -m memetracker server --tailscale %*
pause
