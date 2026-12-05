@echo off
chcp 65001 >nul
cd /d "%~dp0"
set HF_HUB_OFFLINE=1
if not exist ".venv\Scripts\python.exe" (echo Run Install-Assistant.bat first. & pause & exit /b 1)
.venv\Scripts\python.exe -m assistant %*
pause
