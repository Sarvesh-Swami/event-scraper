@echo off
REM Event Scrapper - one-click start on Windows
cd /d "%~dp0"

REM use an existing virtual environment (venv or .venv), or create .venv
set "PY="
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY (
    echo Creating virtual environment in .venv ...
    python -m venv .venv || goto :error
    set "PY=.venv\Scripts\python.exe"
)

echo Checking requirements...
"%PY%" -m pip install -q -r requirements.txt || goto :error

echo.
echo  Event Scrapper running at  http://127.0.0.1:8000
echo  Logs: %~dp0logs\scrapper.log   Saved searches: %~dp0logs\runs\
echo  Press Ctrl+C to stop.
echo.
"%PY%" -m uvicorn app.main:app --reload --reload-exclude "logs/*" --reload-exclude "cache/*" --port 8000
goto :eof

:error
echo Setup failed. Check that Python 3.10+ is installed and on PATH.
pause
