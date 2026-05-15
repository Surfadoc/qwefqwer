@echo off
REM Build MediVoice into dist\MediVoice\ on Windows 11.
REM Run from the repo root in a Developer PowerShell or normal cmd.exe.

setlocal
where python >nul 2>nul
if errorlevel 1 (
    echo Python 3.10+ is required and must be on PATH.
    exit /b 1
)

if not exist .venv\Scripts\python.exe (
    python -m venv .venv
)

call .venv\Scripts\activate.bat

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller==6.10.0

pyinstaller scripts\medivoice.spec --clean --noconfirm
if errorlevel 1 exit /b 1

echo.
echo Build complete: dist\MediVoice\MediVoice.exe
echo Next: run installer\build_installer.bat to produce the .exe installer.
endlocal
