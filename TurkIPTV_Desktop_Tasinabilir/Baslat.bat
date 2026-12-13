@echo off
:: Request Administrator elevation if not running as Admin
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo Requesting Administrator privileges to bypass Windows Security...
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
set PATH=%~dp0_internal;%PATH%
start "" "%~dp0TurkIPTV_Desktop.exe"
