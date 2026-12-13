@echo off
cd /d "%~dp0"
set PATH=%~dp0_internal;%PATH%
start "" "%~dp0TurkIPTV_Desktop.exe"
