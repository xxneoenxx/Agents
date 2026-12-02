@echo off
rem Meme Radar startet ab jetzt bei jeder Windows-Anmeldung unsichtbar im Hintergrund.
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Bitte zuerst einmal Meme-Radar-starten.bat ausfuehren - das richtet Python und Tailscale ein.
  pause
  exit /b 1
)
echo Falls das Fenster von Meme-Radar-starten.bat noch offen ist: bitte zuerst schliessen.
pause

set "DIR=%CD%"
set "VBS=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Meme-Radar.vbs"
rem VBS-Dateien liest Windows im ANSI-Zeichensatz - sonst gehen Umlaute im Pfad kaputt
chcp 1252 >nul
> "%VBS%" echo ' Startet den Meme-Radar-Server unsichtbar - angelegt von Autostart-einrichten.bat
>> "%VBS%" echo Set sh = CreateObject("WScript.Shell")
>> "%VBS%" echo sh.CurrentDirectory = "%DIR%"
>> "%VBS%" echo sh.Run "cmd /c set PYTHONIOENCODING=utf-8&& .venv\Scripts\python.exe -m memetracker server >> meme-radar.log 2>&1", 0, False
chcp 65001 >nul
echo.
echo Autostart eingerichtet.
echo.
choice /C JN /M "Soll der Laptop am Netzteil wach bleiben (kein Energiesparmodus, auch bei zugeklapptem Deckel)"
if errorlevel 2 goto start
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
echo Energieeinstellungen angepasst - nur im Netzbetrieb, der Akku-Betrieb bleibt unveraendert.

:start
echo.
echo Starte den Server jetzt im Hintergrund ...
wscript "%VBS%"
timeout /t 10 >nul
".venv\Scripts\python.exe" -m memetracker link
echo.
echo Log-Datei: %DIR%\meme-radar.log
echo Wieder abschalten: Autostart-entfernen.bat
pause
