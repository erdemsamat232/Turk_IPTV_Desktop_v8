@echo off
net session >nul 2>&1
if %errorLevel% neq 0 (
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)
cd /d "%~dp0"
set PATH=%~dp0_internal;%PATH%
start "" "%~dp0TurkIPTV_Desktop.exe"
