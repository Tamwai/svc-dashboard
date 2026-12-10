@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 统一走安全启动链：凭据注入 + 服务启动（与 start-secure.bat 一致）
call "%~dp0start-secure.bat"
