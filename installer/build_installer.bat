@echo off
REM Compile the Inno Setup installer for MediVoice.

setlocal
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist %ISCC% (
    echo Inno Setup 6 is required. Install from https://jrsoftware.org/isinfo.php
    exit /b 1
)

if not exist ..\dist\MediVoice\MediVoice.exe (
    echo Run scripts\build.bat first so dist\MediVoice\ exists.
    exit /b 1
)

%ISCC% medivoice.iss
endlocal
