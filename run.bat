@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "PY=%MDSTUDIO_PYTHON%"
if defined PY goto :run

for /f "delims=" %%i in ('where python 2^>nul') do (
    set "PY=%%i"
    goto :run
)

:run
if not defined PY (
    echo [ERROR] python not found in PATH.
    echo Install Python 3.10+ and run: pip install markitdown[all]
    pause
    exit /b 1
)

"%PY%" "%~dp0main.py" %*
if errorlevel 1 pause
endlocal
