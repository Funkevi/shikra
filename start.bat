@echo off
rem Starts Shikra in a window of its own. The first time it makes a Python environment in this folder and fetches what it needs.
cd /d "%~dp0"
if exist .venv\Scripts\shikra.exe goto run
echo Setting up Shikra. This happens once and takes a few minutes.
py -3 -m venv --clear .venv 2>nul || python -m venv --clear .venv || goto nopython
.venv\Scripts\python -c "import sys; sys.exit(sys.version_info < (3, 12))" || goto nopython
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -e ".[desktop]" || goto failed
:run
.venv\Scripts\python start.py window %*
if errorlevel 1 pause
exit /b
:nopython
echo Shikra needs Python 3.12 or newer: https://www.python.org/downloads/
pause
exit /b 1
:failed
echo The setup did not finish. The lines above say why.
pause
exit /b 1
