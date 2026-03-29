@echo off
setlocal

cd /d "%~dp0"
set "PYTHONPATH=%~dp0src;%PYTHONPATH%"

set "PYTHON_CMD="

if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON_CMD=%~dp0.venv\Scripts\python.exe"
    goto run_app
)

python -c "import PySide6" >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PYTHON_CMD=python"
    goto run_app
)

py -3.10 -c "import PySide6" >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PYTHON_CMD=py -3.10"
    goto run_app
)

py -3 -c "import PySide6" >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PYTHON_CMD=py -3"
    goto run_app
)

echo.
echo Failed to find a Python interpreter with PySide6 installed.
echo Please install dependencies with: python -m pip install -e .
pause
exit /b 1

:run_app
%PYTHON_CMD% -m chat_simulator

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Failed to start Chat Simulator.
    echo Please make sure Python and project dependencies are installed.
    pause
)

endlocal
