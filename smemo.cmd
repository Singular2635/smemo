@echo off
rem Doppelklick-Fallback: Smemo-Launcher (Backend, Frontend, Aufnahme, Einrichtung).
rem Die eigentliche Doppelklick-Datei ist smemo.pyw (ohne Konsolenfenster).
rem Dieser Wrapper hilft nur, wenn Python nicht mit .pyw verknuepft ist.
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
  echo Danach genuegt ein Doppelklick auf smemo.pyw.
  pause
  exit /b 1
)

set "PYW="
if /I not "%SMEMO_LAUNCHER_CONSOLE%"=="1" (
  where pythonw >nul 2>nul && set "PYW=pythonw"
)
if defined PYW (
  start "" %PYW% "%~dp0smemo.pyw" %*
  exit /b 0
)

%PY% "%~dp0smemo.pyw" %*
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo Launcher mit Fehler beendet ^(Code %EXITCODE%^). Details: launcher-error.log
  pause
)
exit /b %EXITCODE%
