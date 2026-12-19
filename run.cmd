@echo off
setlocal
cd /d "%~dp0"
set PIP_CONFIG_FILE=NUL
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || goto error
)
.venv\Scripts\python.exe -m pip --isolated install --disable-pip-version-check --no-index --find-links=wheels -r requirements.txt || goto error
.venv\Scripts\python.exe -B app.py || goto error
exit /b 0
:error
echo Check that Python 3.12 x64 with Tcl/Tk and the Python launcher is installed and this folder is writable.
pause
exit /b 1
