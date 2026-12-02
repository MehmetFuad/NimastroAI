@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" app.py
    exit /b
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw app.py
    exit /b
)
echo Python bulunamadi. https://www.python.org/downloads/ adresinden Python 3.11/3.12 kurun.
pause
