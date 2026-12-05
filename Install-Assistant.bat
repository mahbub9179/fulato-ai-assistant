@echo off
chcp 65001 >nul
title Assistant setup
cd /d "%~dp0"
where uv >nul 2>nul || (echo uv was not found. Install it from https://docs.astral.sh/uv/ and run again. & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" uv venv .venv --python 3.11
uv pip install --python .venv\Scripts\python.exe -q rich requests psutil
.venv\Scripts\python.exe setup\install.py %*
echo.
pause
