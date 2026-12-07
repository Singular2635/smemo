@echo off
rem Doppelklick: Smemo-Aufnahme-GUI (startet Backend bei Bedarf, Mikro + Programme).
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0gui.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo Aufnahme-Fenster mit Fehler beendet.
) else (
  echo Aufnahme-Fenster geschlossen.
)
pause
exit /b %EXITCODE%
