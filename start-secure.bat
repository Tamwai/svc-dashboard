@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0inject-credentials.ps1"
if not "%SVC_RESTART_DETACHED%"=="1" (
    echo.
    echo Service stopped. Press any key to close this window ...
    pause
)
