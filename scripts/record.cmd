@echo off
rem Doppelklick-Aufnahme: startet Backend bei Bedarf und nimmt sofort auf.
rem Liegt in scripts/ - gearbeitet wird im Projektordner.
setlocal
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0record.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo Aufnahme mit Fehler beendet.
) else (
  echo Aufnahme beendet - Verarbeitung laeuft im Backend.
)
pause
exit /b %EXITCODE%
