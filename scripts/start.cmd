@echo off
rem Doppelklick-Start für Smemo: führt start.ps1 ohne Rückfragen aus.
rem Liegt in scripts/ - gearbeitet wird im Projektordner.
setlocal
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo Start fehlgeschlagen. Siehe Ausgabe oben.
) else (
  echo Smemo laeuft. Dieses Fenster kann geschlossen werden.
)
pause
exit /b %EXITCODE%
