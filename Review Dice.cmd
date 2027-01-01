@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=%CD%\.venv\Scripts\python.exe"
"%PY%" -B -c "import numpy,PIL" >nul 2>&1
if errorlevel 1 if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" set "PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
"%PY%" -B -c "import numpy,PIL" >nul 2>&1
if errorlevel 1 (
    echo Install Python 3.12 with python -m pip install -r requirements.txt
    pause
    exit /b 1
)
set "SKIP="
if /i "%~1"=="--skip-corrupt" (
    set "SKIP=--skip-corrupt"
    shift
)
if /i "%~1"=="--process" (
    "%PY%" -B dice-reader\learning\capture_loop.py process %SKIP%
) else if /i "%~1"=="--refresh" (
    "%PY%" -B dice-reader\learning\capture_loop.py %SKIP%
) else if /i "%~1"=="--verify" (
    "%PY%" -B dice-reader\learning\capture_loop.py process --open %SKIP%
) else if /i "%~1"=="--trial" (
    "%PY%" -B dice-reader\learning\capture_trial.py "%~2" %SKIP%
) else if /i "%~1"=="--export" (
    "%PY%" -B dice-reader\learning\capture_loop.py export "%~2" %SKIP%
) else if /i "%~1"=="--import" (
    "%PY%" -B dice-reader\learning\capture_loop.py import %SKIP%
) else if "%~1"=="" (
    "%PY%" -B dice-reader\learning\capture_loop.py --open %SKIP%
) else (
    "%PY%" -B dice-reader\learning\capture_loop.py approve "%~f1" --open %SKIP%
)
if errorlevel 1 (
    pause
    exit /b 1
)
