@echo off
rem Doppelklick: Smemo-Launcher (Backend, Frontend, Aufnahme, Einrichtung).
rem Ohne Konsolenfenster (pythonw); Fehler landen in launcher-error.log.
rem Mit SMEMO_LAUNCHER_CONSOLE=1 oder --check bleibt die Konsole sichtbar.
setlocal
cd /d "%~dp0"

rem --check braucht die Konsole (Ausgabe fuer Skripte/Diagnose)
echo %* | findstr /I /C:"--check" >nul && set "SMEMO_LAUNCHER_CONSOLE=1"

set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
  where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  echo Python 3.10+ wurde nicht gefunden.
  echo Bitte installieren: https://www.python.org/downloads/
  pause
  exit /b 1
)

set "PYW="
if /I not "%SMEMO_LAUNCHER_CONSOLE%"=="1" (
  where pythonw >nul 2>nul && set "PYW=pythonw"
)
if defined PYW (
  start "" %PYW% "%~dp0smemo.py" %*
  exit /b 0
)

%PY% "%~dp0smemo.py" %*
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo Launcher mit Fehler beendet ^(Code %EXITCODE%^). Details: launcher-error.log
  pause
)
exit /b %EXITCODE%
