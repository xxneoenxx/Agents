@echo off
rem Schaltet den Autostart von Meme Radar ab und beendet den laufenden Server.
chcp 65001 >nul
set "VBS=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Meme-Radar.vbs"
if exist "%VBS%" (del "%VBS%" && echo Autostart entfernt.) else (echo Es war kein Autostart eingerichtet.)
echo Beende den laufenden Meme-Radar-Server ...
powershell -NoProfile -Command "$p = '*memetracker' + ' server*'; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like $p -and $_.ProcessId -ne $PID } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; 'Beendet: PID ' + $_.ProcessId }"
echo Fertig. Energieeinstellungen setzt du bei Bedarf unter Einstellungen - System - Netzbetrieb zurueck.
pause
