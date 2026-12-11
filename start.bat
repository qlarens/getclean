@echo off
cd /d "%~dp0"
if exist "build\GetClean.exe" (
    start "" "build\GetClean.exe"
    exit /b
)
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "run.py"
    exit /b
)
echo Install Python 3.11+ and follow README.md, or download GetClean.exe from Releases.
pause
